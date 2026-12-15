"""Importer container: loads every SHL/Elitserien and SDHL season into Postgres (standings, logos, player and goalie stats for
the regular season and playoffs, SM champions), then refreshes the seasons in progress once a day, and picks up newly started seasons.
shl.se/sdhl.se (league_site.py) are the primary source; stats.swehockey.se (swehockey.py) only fills seasons, stages and fields they lack.
The web container only reads the database. Run as `python importer.py`."""
import colorsys
import pathlib
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Iterator

import requests

import db
from counts import TeamMatcher
from league_site import HEADERS, LeagueSite
from models import LEAGUES, SWE_LEAGUES, GameRecord, Goalie, Skater, Standing
from playoff import Playoff
from swehockey import GoalieMatcher, Swehockey, TeamCodes, mark_ranked

# Finals that were stopped (COVID-19): SDHL's ended after one game. SHL 2019/20 played no playoffs, so it needs no entry.
NO_CHAMPION = {("sdhl", "2019/2020")}
MIME = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
GREY = "#7a869a"


def brand_colour(svg: str) -> str:
    """Highest-scoring saturated fill in the logo. ponytail: crude (occurrence-weighted, not area-weighted);
    hand-fix with `UPDATE team SET colour=…` if a colour looks off — existing entries are never overwritten."""
    c: Counter = Counter()
    for h in re.findall(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-fA-F])", svg):
        h = h if len(h) == 6 else "".join(ch * 2 for ch in h)
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        _, l, s = colorsys.rgb_to_hls(r, g, b)
        if s > 0.35 and 0.15 < l < 0.8:
            c["#" + h.lower()] += s * (1 - abs(l - 0.4))  # favour strong, mid-dark colours over pale tints
    return c.most_common(1)[0][0] if c else GREY


REFRESH_EVERY = timedelta(hours=24)  # the daily refresh of the seasons in progress
LAST_REFRESH = "last_refresh"


def refresh_due(last: datetime | None, now: datetime) -> bool:
    """True if the daily refresh has never run or its last run is a day old or more."""
    return last is None or now - last >= REFRESH_EVERY


def stages(season: dict) -> Iterator[tuple[str, str | None, str, int | None]]:
    """A season's two stages as (stage, league-site id, state, Swehockey series id)."""
    yield "regular", season["ssgt"], season["state"], season["swe_regular"]
    yield "playoffs", season["playoff_ssgt"], season["playoff_state"] or season["state"], season["swe_playoff"]


@dataclass(frozen=True)
class StatGaps:
    """How many skater rows, goalie rows and goalie rows with minutes a season and stage has stored."""
    skaters: int
    goalies: int
    minutes: int

    @property
    def needs_skaters(self) -> bool:
        return not self.skaters

    @property
    def needs_goalies(self) -> bool:
        return not self.goalies

    @property
    def needs_minutes(self) -> bool:
        return bool(self.goalies) and not self.minutes

    @property
    def any(self) -> bool:
        return not (self.skaters and self.goalies and self.minutes)


class ChampionFinder:
    """The SM champion of a finished season: the winner of the final, from the site's playoff games (SHL), else from Swehockey's
    playoff page (SDHL, which has no games module, and SHL seasons whose games shl.se lists without names or with codes: 2013/14,
    2017-2022). The first source whose winner matches a club of the season wins."""

    def __init__(self, sites: dict[str, LeagueSite], swe: Swehockey) -> None:
        self.sites, self.swe = sites, swe

    def find(self, season: dict, teams: dict[str, str]) -> str | None:
        league, matcher = season["league"], TeamMatcher(teams)
        sources = []
        if LEAGUES[league].has_games and season["playoff_ssgt"]:
            sources.append(lambda: Playoff(self.sites[league].games(season["playoff_ssgt"])).final())
        if season["swe_playoff"]:
            sources.append(lambda: self.swe.final(season["swe_playoff"]))
        for source in sources:
            try:
                final = source()
            except requests.RequestException as e:
                print(league, season["name"], "champion source skipped:", repr(e), flush=True)
                continue
            tid = final and matcher.match(final[0])
            if tid:
                return tid
        return None


class Importer:
    def __init__(self, store: db.Store, sites: dict[str, LeagueSite], swe: Swehockey, http=requests, pause: float = 0.5) -> None:
        self.store, self.sites, self.swe, self.http, self.pause = store, sites, swe, http, pause
        self.champions = ChampionFinder(sites, swe)

    @classmethod
    def connect(cls) -> "Importer":
        store = db.Store(db.connect())
        db.init(store.conn)
        return cls(store, {k: LeagueSite(v) for k, v in LEAGUES.items()}, Swehockey())

    # ---- standings and logos
    def refresh_active(self, league: str) -> str | None:
        """Re-fetch a league's season in progress. Returns its name, or None if there is none or the fetch failed."""
        name = self.store.active_season(league)
        if name is None:
            return None
        try:
            self.store.save_standings(league, name, self.sites[league].standings(self.store.active_ssgt(league)))
        except requests.RequestException:
            return None
        return name

    def fetch_logos(self) -> None:
        """Download logos not yet stored. Teams keep their grey default colour if the logo isn't an SVG."""
        for t in self.store.logos_missing():
            r = self.http.get(t["logo_url"], timeout=30, headers=HEADERS)
            if not r.ok:
                continue
            ext = pathlib.PurePosixPath(t["logo_url"].split("?")[0]).suffix.lower()
            self.store.save_logo(t["team_id"], r.content, MIME.get(ext, "image/png"), brand_colour(r.text) if ext == ".svg" else GREY)
            time.sleep(self.pause * 0.4)

    def import_club_logos(self) -> None:
        """Logo urls for the Swehockey-only leagues' clubs, by name from the district pages (fetch_logos downloads them). Only fetched
        while a club lacks one. ponytail: the district page's name must sit inside the table's name ('Piteå' in 'Piteå HC'); a club
        whose names differ keeps the grey circle, and a short district name can match the wrong club (hand-fix with UPDATE team SET logo_url=…)."""
        missing = self.store.swe_teams_without_logo()
        if not missing:
            return
        try:
            clubs = self.swe.clubs()
        except requests.RequestException as e:
            print("district clubs skipped:", repr(e), flush=True)
            return
        logos = {c.name: c.logo for c in clubs}
        known = TeamMatcher({n: n for n in logos})
        for team_id, name in missing.items():
            if hit := known.match(name):
                self.store.save_logo_url(team_id, logos[hit])

    def swehockey_standings(self, league: str, season: str, series: int) -> list[Standing]:
        """A season's table from Swehockey, with team ids matched to the league's known clubs; a club the league site never had
        gets the id 'swe:<name>' (grey, no logo)."""
        known, used, out = TeamMatcher(self.store.league_teams(league)), set(), []
        for r in self.swe.standings(series):
            tid = known.without(used).match(r.team) or f"swe:{r.team}"
            used.add(tid)
            out.append(replace(r, team_id=tid))
        return out

    # ---- seasons
    def discover_seasons(self, league: str) -> None:
        """Add a league's seasons that appeared on its site. A season that was active and is now closed gets its final table
        fetched before it is marked closed. Never raises: on any failure the stored seasons are kept."""
        site = self.sites[league]
        try:
            found = site.discover(self.store.active_ssgt(league))
            if len(found) < LEAGUES[league].min_seasons:  # the page layout probably changed; don't trust a partial parse
                raise ValueError(f"{league}: only {len(found)} seasons parsed")
            known = self.store.known_seasons(league)
            for f in found:
                k = known.get(f.name)
                if k is None:
                    self.store.add_season(league, f)
                    print("new season", league, f.name, f.state, flush=True)
                    continue
                self.store.update_season_ids(league, f)
                if k["state"] == "active" and f.state == "closed" and f.ssgt:
                    self.store.save_standings(league, f.name, site.standings(f.ssgt))  # final table first, then close
                    self.store.close_season(league, f.name)
                    print("closed season", league, f.name, flush=True)
        except (requests.RequestException, ValueError, StopIteration, AttributeError, TypeError) as e:
            print(f"{league} season discovery failed, keeping stored seasons:", repr(e), flush=True)

    def discover_swehockey(self, league: str) -> None:
        """Store each season's Swehockey series ids, and add the seasons only Swehockey has (SDHL 2011/12, 2012/13: Riksserien).
        Seasons whose ids are both known are not fetched again. Never raises."""
        try:
            newest = self.store.newest_season(league)
            for name, ids in self.swe.seasons(league, skip=self.store.swehockey_done(league)).items():
                if name < newest:  # a closed season the league site never had
                    self.store.add_swehockey_season(league, name)
                self.store.set_swehockey_ids(league, name, ids["regular"], ids["playoff"])
        except (requests.RequestException, IndexError, ValueError) as e:
            print(f"{league} Swehockey season discovery failed:", repr(e), flush=True)

    def import_swe_league(self, league: str) -> None:
        """A Swehockey-only league: add the seasons its name rule finds (the newest is the active one), then each season's table: a closed
        season once, the active one on every run. A season a newer one has replaced gets its final table and is closed. Never raises."""
        try:
            found = self.swe.league_seasons(SWE_LEAGUES[league], skip=self.store.swehockey_done(league))
            known = self.store.known_seasons(league)
            newest = max(set(known) | set(found), default=None)
            for name, ids in found.items():
                self.store.save_swe_season(league, name, known[name]["state"] if name in known else "active" if name == newest else "closed",
                                           ids["regular"], ids["playoff"])
                print("new season" if name not in known else "season", league, name, flush=True)
        except (requests.RequestException, IndexError, ValueError) as e:
            print(f"{league} Swehockey season discovery failed, keeping stored seasons:", repr(e), flush=True)
        for s in self.store.seasons(league):
            if not s["swe_regular"] or (s["state"] == "closed" and self.store.has_standings(league, s["name"])):
                continue
            try:
                self.store.save_standings(league, s["name"], self.swehockey_standings(league, s["name"], s["swe_regular"]))
            except requests.RequestException as e:
                print(league, s["name"], "standings skipped:", repr(e), flush=True)
                continue
            if s["state"] == "active" and s["name"] != self.store.newest_season(league):
                self.store.close_season(league, s["name"])
            time.sleep(self.pause)

    # ---- player stats
    def save_stats(self, kind: type, league: str, season: str, ssgt: str, state: str, stage: str) -> int:
        """Replace one season's skater or goalie stats of one stage with what the league site has now. SDHL's feed has no
        goalie minutes, so its rows are ranked later from Swehockey's (fill_from_swehockey)."""
        site = self.sites[league]
        rows = (site.skaters if kind is Skater else site.goalies)(ssgt, state)
        self.store.replace_stats(kind, league, season, stage, rows)
        return len(rows)

    def fill_from_swehockey(self, league: str, season: str, stage: str, series: int | None, codes: TeamCodes) -> bool:
        """Fill one season and stage from Swehockey's 'Players By Team' page where the league site left it empty: skaters or goalies
        it has no rows for, and goalie minutes it lacks (all of SDHL), which also set valid_ranking by Swehockey's 40% rule.
        The page is fetched only while something is missing. `codes` maps Swehockey team names to site team codes, across seasons.
        Returns False if Swehockey could not be read (so the caller tries again later)."""
        s = self.store
        gaps = StatGaps(s.stat_count(Skater, league, season, stage), s.stat_count(Goalie, league, season, stage),
                        s.stat_count(Goalie, league, season, stage, "mip_seconds"))
        if not series or not gaps.any:
            return True
        try:
            skaters, goalies = self.swe.players(series)
        except requests.RequestException as e:
            print(league, season, stage, "Swehockey skipped:", repr(e), flush=True)
            return False
        codes.learn(skaters + goalies, s.site_names(league, season, stage))
        goalies = mark_ranked(goalies)
        with s.transaction():
            if gaps.needs_skaters:
                s.insert_stats(league, season, stage, [Skater.from_swehockey(x, codes(x.team)) for x in skaters])
            if gaps.needs_goalies:
                s.insert_stats(league, season, stage, [Goalie.from_swehockey(x, codes(x.team)) for x in goalies])
            elif gaps.needs_minutes:
                for rid, (mip, valid) in GoalieMatcher(goalies, codes).match(s.goalie_ids(league, season, stage)).items():
                    s.set_minutes(rid, mip, valid)
        print(league, season, stage, "Swehockey:", len(skaters) if gaps.needs_skaters else 0, "skaters,", len(goalies), "goalies", flush=True)
        return True

    def refresh_summaries(self) -> None:
        """Fetch skater and goalie stats (regular season and playoffs) of each stage: a closed stage once (then it is marked loaded
        and never fetched again), an active season on every run. Then fill what the site lacks from Swehockey. A season the API
        cannot serve (SDHL 2014/15 returns HTTP 500) is logged and retried next time, not allowed to stop the others. Newest seasons
        first, so Swehockey team names learned there also name the clubs of older seasons."""
        codes: dict[str, TeamCodes] = defaultdict(TeamCodes)
        for s in self.store.seasons():
            league, name = s["league"], s["name"]
            for stage, ssgt, state, series in stages(s):
                if state == "closed" and self.store.is_loaded(league, name, stage, "stats"):
                    continue
                complete = self.fill_from_swehockey(league, name, stage, series, codes[league]) if not ssgt else True
                for kind in (Skater, Goalie) if ssgt else ():
                    try:
                        print(league, name, stage, kind.TABLE, self.save_stats(kind, league, name, ssgt, state, stage), "rows", flush=True)
                    except requests.RequestException as e:
                        complete = False
                        print(league, name, stage, kind.TABLE, "unavailable on the league site:",
                              e.response.status_code if getattr(e, "response", None) is not None else e, flush=True)
                    time.sleep(self.pause)
                if ssgt:
                    complete = self.fill_from_swehockey(league, name, stage, series, codes[league]) and complete
                if state == "closed" and complete:
                    self.store.mark_loaded(league, name, stage, "stats")

    def update_champions(self) -> None:
        """The SM champion of each closed final, looked up once (a final with no champion found is final too: 2019/20 had none)."""
        for s in self.store.seasons_without_champion():
            league, name = s["league"], s["name"]
            if league in SWE_LEAGUES or self.store.is_loaded(league, name, "playoffs", "champion"):
                continue  # a Swehockey-only league has no SM final to find
            if (league, name) in NO_CHAMPION:
                self.store.mark_loaded(league, name, "playoffs", "champion")
                continue
            teams = self.store.league_teams(league, name)
            tid = self.champions.find(s, teams)
            self.store.mark_loaded(league, name, "playoffs", "champion")
            if not tid:
                print(league, name, "champion not found", flush=True)
                continue
            self.store.set_champion(league, name, tid, teams[tid])
            print(league, name, "champion", teams[tid], flush=True)

    # ---- games, profiles and game logs
    def fill_team_uuids(self) -> None:
        """Clubs stored before the uuid column existed get theirs from their seasons' standings (newest first, until none lacks one)."""
        tried: set[tuple[str, str]] = set()
        while True:
            todo = [r for r in self.store.teams_missing_uuid() if (r["league"], r["season"]) not in tried]
            if not todo:
                return
            r = todo[0]
            tried.add((r["league"], r["season"]))
            try:
                self.store.save_standings(r["league"], r["season"], self.sites[r["league"]].standings(r["ssgt"]))
            except requests.RequestException as e:
                print(r["league"], r["season"], "team uuids skipped:", repr(e), flush=True)
            time.sleep(self.pause)

    def season_games(self, league: str, season: str, ssgt: str | None, series: int | None, uuids: dict[str, str]) -> list[GameRecord]:
        """A season stage's games with the clubs resolved to team ids: from the league site's games module by club uuid where it
        has one (SHL), else from Swehockey's schedule by club name (SDHL)."""
        if league not in SWE_LEAGUES and self.sites[league].league.has_games and ssgt:
            return [replace(g, home_id=uuids.get(g.home_uuid), away_id=uuids.get(g.away_uuid)) for g in self.sites[league].game_records(ssgt)]
        if series:
            matcher = TeamMatcher(self.store.league_teams(league, season))
            return [replace(g, home_id=matcher.match(g.home_name), away_id=matcher.match(g.away_name)) for g in self.swe.schedule(series)]
        return []

    def import_games(self) -> None:
        """Every game of each season and stage; closed ones already stored are final, the rest is replaced."""
        uuids = self.store.team_ids_by_uuid()
        for s in self.store.seasons():
            league, name = s["league"], s["name"]
            for stage, ssgt, state, series in stages(s):
                if state == "closed" and self.store.is_loaded(league, name, stage, "games"):
                    continue
                try:
                    games = self.season_games(league, name, ssgt, series, uuids)
                except requests.RequestException as e:
                    print(league, name, stage, "games skipped:", repr(e), flush=True)
                    continue
                if games:
                    self.store.replace_stats(GameRecord, league, name, stage, games)
                    print(league, name, stage, len(games), "games", flush=True)
                if state == "closed":
                    self.store.mark_loaded(league, name, stage, "games")
                time.sleep(self.pause)

    def fill_row_clubs(self) -> None:
        """Give rows without a club uuid (Swehockey rows) their club key, so team pages list those players too: the uuid the site's
        rows give the same team code, otherwise the club of that season's standings whose id is the code or whose name it matches. A code that
        matches no club is left without one and logged."""
        keys = self.store.club_keys()
        for league in (*LEAGUES, *SWE_LEAGUES):
            codes = self.store.code_clubs(league)
            for season, code in self.store.rows_without_club(league):
                key = codes.get(code)
                if not key:
                    teams = self.store.league_teams(league, season)
                    team_id = code if code in teams else TeamMatcher(teams).match(code)  # old clubs: the code is the team id
                    key = keys.get(team_id) if team_id else None
                if key:
                    self.store.set_row_club(league, season, code, key)
                else:
                    print(league, season, code, "no club found for its rows", flush=True)

    def import_clubs(self) -> None:
        """Every club's page data, on each daily run (a club's details change: a new chairman, a new address). A failed club is
        kept as it was and tried again next time."""
        for league in LEAGUES:
            for uuid in self.store.club_uuids(league):
                try:
                    self.store.save_club(league, self.sites[league].club(uuid))
                except requests.RequestException as e:
                    print(league, uuid, "club page skipped:", repr(e), flush=True)
                time.sleep(self.pause)

    def import_team_stats(self) -> None:
        """Every club's team totals per season (team pages): a closed season once, the season in progress on every daily run.
        A season whose tables fail is tried again next time."""
        for s in self.store.seasons():
            league, name, ssgt = s["league"], s["name"], s["ssgt"]
            if not ssgt or (s["state"] == "closed" and self.store.team_stats_loaded(league, name)):
                continue
            try:
                rows = self.sites[league].team_seasons(name, ssgt, s["state"])
            except requests.RequestException as e:
                print(league, name, "team tables skipped:", repr(e), flush=True)
                continue
            self.store.replace_team_seasons(league, name, rows)
            print(league, name, len(rows), "team totals", flush=True)
            time.sleep(self.pause)

    def import_profiles(self) -> None:
        """Bio and portrait for every player with a uuid that has none stored yet. ponytail: a player the site has no page for
        is asked again on every run; add a 'checked' marker if that gets slow."""
        for league, site in self.sites.items():
            for uuid in self.store.missing_profile_ids(league):
                try:
                    profile = site.profile(uuid)
                except requests.RequestException as e:
                    print(league, uuid, "profile skipped:", repr(e), flush=True)
                    continue
                if profile:
                    self.store.save_profile(league, profile)
                time.sleep(self.pause)

    def import_game_logs(self) -> None:
        """Game-by-game lines per player and season (leagues whose site serves them): stored once for closed seasons, re-fetched
        while the season is active. ponytail: one request per player and season, so the first run takes hours."""
        for s in self.store.seasons():
            league, name, site = s["league"], s["name"], self.sites.get(s["league"])
            if league in SWE_LEAGUES or not site.league.has_game_logs:
                continue
            for uuid in self.store.players_to_log(league, name, refetch=s["state"] == "active"):
                try:
                    games = site.game_log(uuid, name)
                except requests.RequestException as e:
                    print(league, name, uuid, "game log skipped:", repr(e), flush=True)
                    continue
                self.store.replace_game_log(league, name, uuid, games)
                time.sleep(self.pause)

    # ---- runs
    def sync(self) -> None:
        for league in LEAGUES:
            self.discover_seasons(league)
            self.discover_swehockey(league)
        for league in SWE_LEAGUES:
            self.import_swe_league(league)
        for s in self.store.seasons():
            league, name = s["league"], s["name"]
            if league in SWE_LEAGUES or (self.store.has_standings(league, name) and s["state"] == "closed"):
                continue  # a Swehockey-only league's tables are loaded by import_swe_league
            try:
                rows = self.sites[league].standings(s["ssgt"]) if s["ssgt"] else []
                if not rows and s["swe_regular"] and s["state"] == "closed":  # the site has no table (SDHL 2011/12-2015/16)
                    rows = self.swehockey_standings(league, name, s["swe_regular"])
            except requests.RequestException as e:
                print(league, name, "standings skipped:", repr(e), flush=True)
                continue
            self.store.save_standings(league, name, rows)
            print(league, name, len(rows), "teams", flush=True)
            time.sleep(self.pause)  # be polite
        self._finish()

    def daily(self) -> None:
        """Once a day, per league: pick up new seasons, refresh the season in progress (standings and player stats), new logos. The
        Swehockey-only leagues have no site: their seasons and tables come from import_swe_league, their players from refresh_summaries."""
        for league in LEAGUES:
            self.discover_seasons(league)
            self.discover_swehockey(league)
            self.refresh_active(league)
        for league in SWE_LEAGUES:
            self.import_swe_league(league)
        self._finish()

    def _finish(self) -> None:
        self.import_club_logos()
        self.fetch_logos()
        self.refresh_summaries()
        self.update_champions()
        self.fill_team_uuids()
        self.fill_row_clubs()
        self.import_games()
        self.import_team_stats()
        self.import_clubs()
        self.import_profiles()
        self.import_game_logs()
        self.store.set_state(LAST_REFRESH)

    def run(self) -> None:
        """The full import runs only into an empty database; after that, a container restart (a rebuild) loads nothing it already
        has, and the daily refresh runs when its last run is a day old (so at most once a day, also across restarts).
        One failed run must not stop the container: it is logged and tried again later."""
        while True:
            try:
                if self.store.is_empty():
                    self.sync()  # initial import: every season
                break
            except Exception as e:
                print("initial import failed, retrying in 10 minutes:", repr(e), flush=True)
                time.sleep(600)
        while True:
            last = self.store.get_state(LAST_REFRESH)
            if refresh_due(last, datetime.now(timezone.utc)):
                try:
                    self.daily()
                    print("daily refresh done", flush=True)
                except Exception as e:
                    print("daily refresh failed:", repr(e), flush=True)
            time.sleep(3600)  # checked hourly: a restart does not move the daily refresh


if __name__ == "__main__":
    Importer.connect().run()
