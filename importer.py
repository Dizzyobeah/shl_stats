"""Importer container: loads every SHL/Elitserien and SDHL season into Postgres (standings, logos, player and goalie stats for
the regular season and playoffs, SM champions), then refreshes the seasons in progress once a day, and picks up newly started seasons.
shl.se/sdhl.se (league_site.py) are the primary source; stats.swehockey.se (swehockey.py) only fills seasons, stages and fields they lack.
The web container only reads the database. Run as `python importer.py`."""
import colorsys
import io
import os
import pathlib
import re
import socket
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Iterator

import requests
from PIL import Image

import db
from counts import TeamMatcher, fallback_colour
from league_site import HEADERS, LeagueSite
from models import LEAGUES, SWE_LEAGUES, Fixture, GameRecord, Goalie, Skater, Standing, extra_series, local_now, series_kind
from playoff import Playoff
from swehockey import GoalieMatcher, SweGoalie, SweSkater, Swehockey, TeamCodes, mark_ranked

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


def brand_colour_image(data: bytes) -> str:
    """The same pick for a PNG/JPEG/WebP logo: the strongest mid-dark colour by pixel count, ignoring transparent, white and near-black
    pixels (a crest's background and outline). GREY if there is none or the bytes are no image."""
    try:
        img = Image.open(io.BytesIO(data)).convert("RGBA")
    except (OSError, ValueError, SyntaxError):  # SyntaxError: a PNG with a corrupt chunk
        return GREY
    img.thumbnail((64, 64))
    c: Counter = Counter()
    for r, g, b, a in img.getdata():
        if a < 200:
            continue
        _, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        if s > 0.35 and 0.15 < l < 0.8:
            c["#%02x%02x%02x" % (r, g, b)] += s * (1 - abs(l - 0.4))
    return c.most_common(1)[0][0] if c else GREY


def logo_colour(team_id: str, content: bytes | None, mime: str | None) -> str:
    """A club's bar colour: its logo's brand colour, or (no logo, or none strong enough) its own fallback colour, never grey."""
    colour = GREY
    if content:
        colour = brand_colour(bytes(content).decode("utf-8", "ignore")) if (mime or "").startswith("image/svg") else brand_colour_image(bytes(content))
    return fallback_colour(team_id) if colour == GREY else colour


ALL_LEAGUES = (*LEAGUES, *SWE_LEAGUES)
REFRESH_EVERY = timedelta(hours=24)  # a league is refreshed once a day (and at first, when it has never been)
SCHEDULE_EVERY = timedelta(hours=1)  # how often an instance looks for the refreshes that are due
POLL_SECONDS = 30                    # how often an idle instance looks at the queue


def refresh_key(league: str) -> str:
    """import_state key of a league's last finished refresh."""
    return f"refresh:{league}"


def refresh_due(last: datetime | None, now: datetime) -> bool:
    """True if the league's refresh has never run or its last run is a day old or more."""
    return last is None or now - last >= REFRESH_EVERY


SITE_STAGES = ("regular", "playoffs")  # the stages the league site serves; any other stage is read from Swehockey only


def stages(season: dict, extra: dict[str, list[int]] | None = None) -> Iterator[tuple[str, str | None, str, list[int]]]:
    """A season's stages as (stage, league-site id, state, Swehockey series ids): the regular season and the playoffs, then each
    series in `extra` (a Swehockey-only league's series read as stages of their own, see models.extra_series)."""
    extra = dict(extra or {})
    yield "regular", season["ssgt"], season["state"], _one(season["swe_regular"]) + extra.pop("regular", [])  # a merged league's second group
    yield "playoffs", season["playoff_ssgt"], season["playoff_state"] or season["state"], _one(season["swe_playoff"]) + extra.pop("playoff", [])
    for stage, ids in extra.items():
        yield stage, None, season["state"], ids


def _one(series: int | None) -> list[int]:
    return [series] if series else []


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

    def find(self, season: dict, teams: dict[str, str], finals: tuple[list[int], list[int]] = ((), ())) -> tuple[str, str | None] | None:
        """(champion id, beaten finalist's id or None) of the first source whose winner matches a club. A Swehockey-only league's
        `finals` are its separate final series (before, after the playoff page): Hockeyettan's playoff pages only give each group's winner."""
        league, matcher = season["league"], TeamMatcher(teams)
        sources = []
        if league in LEAGUES and LEAGUES[league].has_games and season["playoff_ssgt"]:
            sources.append(lambda: Playoff(self.sites[league].games(season["playoff_ssgt"])).final())
        sources += [lambda sid=sid: self.swe.final(sid) for sid in finals[0]]
        if season["swe_playoff"]:
            sources.append(lambda: self.swe.final(season["swe_playoff"]))
        sources += [lambda sid=sid: self.swe.final(sid) for sid in finals[1]]
        for source in sources:
            try:
                final = source()
            except requests.RequestException as e:
                print(league, season["name"], "champion source skipped:", repr(e), flush=True)
                continue
            tid = final and matcher.match(final[0])
            if tid:
                return tid, matcher.match(final[1])
        return None


class Importer:
    def __init__(self, store: db.Store, sites: dict[str, LeagueSite], swe: Swehockey, http=requests, pause: float = 0.5,
                 frontend: tuple[str, str] | None = None) -> None:
        self.store, self.sites, self.swe, self.http, self.pause = store, sites, swe, http, pause
        self.frontend = frontend  # (url, secret) of the Next.js app, told when a league is refreshed; None for a one-off load
        self.champions = ChampionFinder(sites, swe)

    @classmethod
    def connect(cls) -> "Importer":
        store = db.Store(db.connect())
        db.init(store.conn)
        url, secret = os.environ.get("APP_URL"), os.environ.get("REVALIDATE_SECRET")
        return cls(store, {k: LeagueSite(v) for k, v in LEAGUES.items()}, Swehockey(), frontend=(url, secret) if url and secret else None)

    def notify_frontend(self, league: str) -> None:
        """Tell the frontend a league's data changed, so its cached pages are fetched again. A failure only delays that until the
        frontend's cache expires (a day), so it is logged, not raised."""
        if not self.frontend:
            return
        url, secret = self.frontend
        try:
            self.http.post(f"{url}/api/revalidate", json={"league": league}, headers={"x-revalidate-secret": secret}, timeout=10)
        except requests.RequestException as e:
            print(f"{league}: could not tell the frontend to refresh:", repr(e), flush=True)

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

    def fetch_logos(self, league: str) -> None:
        """Download a league's logos not yet stored; each club's bar colour is read from its logo (SVG fills or PNG pixels)."""
        for t in self.store.logos_missing(league):
            r = self.http.get(t["logo_url"], timeout=30, headers=HEADERS)
            if not r.ok:
                continue
            ext = pathlib.PurePosixPath(t["logo_url"].split("?")[0]).suffix.lower()
            mime = MIME.get(ext, "image/png")
            self.store.save_logo(t["team_id"], r.content, mime, logo_colour(t["team_id"], r.content, mime))
            time.sleep(self.pause * 0.4)

    def fix_grey_colours(self, league: str) -> None:
        """Give every club of the league still on the default grey a colour of its own, from its stored logo (clubs imported before
        colours were read from PNG logos) or, with no logo, its fallback colour. A colour set by hand is never touched."""
        for t in self.store.grey_colours(league):
            self.store.save_colour(t["team_id"], logo_colour(t["team_id"], t["logo"], t["logo_mime"]))

    def import_club_logos(self, league: str) -> None:
        """Logo urls for the Swehockey-only leagues' clubs, by name from the district pages (fetch_logos downloads them). Only fetched
        while a club lacks one. ponytail: the district page's name must sit inside the table's name ('Piteå' in 'Piteå HC'); a club
        whose names differ keeps the grey circle, and a short district name can match the wrong club (hand-fix with UPDATE team SET logo_url=…)."""
        missing = self.store.swe_teams_without_logo(league)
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

    def swehockey_standings(self, league: str, season: str, series: int, group: str = "") -> list[Standing]:
        """A season's table from Swehockey, with team ids matched to the league's known clubs; a club the league site never had
        gets the id 'swe:<name>' (grey, no logo). `group` tags the rows (a merged league's Norra/Södra)."""
        known, used, out = TeamMatcher(self.store.league_teams(league)), set(), []
        for r in self.swe.standings(series):
            tid = known.without(used).match(r.team) or f"swe:{r.team}"
            used.add(tid)
            out.append(replace(r, team_id=tid, group=group))
        return out

    def regular_standings(self, league: str, season: dict) -> list[Standing]:
        """The tables of every regular series of a season (a merged league has one per group, each row tagged with its group: the
        last word of the series name, 'Norra'); one series gives one table without groups."""
        ids = _one(season["swe_regular"]) + self.extra_stages(league, season).get("regular", [])
        names = {r["series_id"]: r["name"] for r in self.store.swe_series(league, season["name"])} if len(ids) > 1 else {}
        return [row for sid in ids for row in self.swehockey_standings(league, season["name"], sid, names.get(sid, "").split(" ")[-1])]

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
                                           ids["regular"], ids["playoff"], ids["series"])
                print("new season" if name not in known else "season", league, name, flush=True)
        except (requests.RequestException, IndexError, ValueError) as e:
            print(f"{league} Swehockey season discovery failed, keeping stored seasons:", repr(e), flush=True)
        for s in self.store.seasons(league):
            if not s["swe_regular"] or (s["state"] == "closed" and self.store.has_standings(league, s["name"])):
                continue
            try:
                self.store.save_standings(league, s["name"], self.regular_standings(league, s))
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

    def players_of(self, series: list[int]) -> tuple[list[SweSkater], list[SweGoalie]]:
        """The skaters and goalies of each series, goalies ranked by Swehockey's 40% rule within their own series."""
        skaters, goalies = [], []
        for sid in series:
            sk, gk = self.swe.players(sid)
            skaters += sk
            goalies += mark_ranked(gk)
        return skaters, goalies

    def replace_from_swehockey(self, league: str, season: str, stage: str, series: list[int], codes: TeamCodes) -> bool:
        """A series read as a stage of its own (a final, a direct qualification, a play-out, a qualification): all its rows come from
        Swehockey, so the stage is replaced from all of its series on every run. Its clubs keep Swehockey's full names: the stage has
        no league-site rows to learn the short codes from. Returns False if Swehockey could not be read (the caller tries again)."""
        try:
            skaters, goalies = self.players_of(series)
        except requests.RequestException as e:
            print(league, season, stage, "Swehockey skipped:", repr(e), flush=True)
            return False
        with self.store.transaction():
            self.store.replace_stats(Skater, league, season, stage, [Skater.from_swehockey(x, codes(x.team)) for x in skaters])
            self.store.replace_stats(Goalie, league, season, stage, [Goalie.from_swehockey(x, codes(x.team)) for x in goalies])
        print(league, season, stage, "Swehockey:", len(skaters), "skaters,", len(goalies), "goalies", flush=True)
        return True

    def extra_stages(self, league: str, season: dict) -> dict[str, list[int]]:
        """The series a Swehockey-only league reads as stages of their own, from the season's stored menu (none for other leagues)."""
        lg = SWE_LEAGUES.get(league)
        if not lg or not lg.extra_kinds:
            return {}
        taken = {x for x in (season["swe_regular"], season["swe_playoff"]) if x}
        menu = [(r["series_id"], r["name"]) for r in self.store.swe_series(league, season["name"])]
        return extra_series(menu, lg.extra_kinds, taken)

    def fill_from_swehockey(self, league: str, season: str, stage: str, series: list[int], codes: TeamCodes) -> bool:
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
            skaters, goalies = self.players_of(series)
        except requests.RequestException as e:
            print(league, season, stage, "Swehockey skipped:", repr(e), flush=True)
            return False
        codes.learn(skaters + goalies, s.site_names(league, season, stage))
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

    def refresh_summaries(self, league: str) -> None:
        """Fetch skater and goalie stats of each stage (regular season, playoffs, and any series read as a stage of its own): a closed
        stage once (then it is marked loaded and never fetched again), an active season on every run. Then fill what the site lacks
        from Swehockey. A season the API cannot serve (SDHL 2014/15 returns HTTP 500) is logged and retried next time, not allowed to
        stop the others. Newest seasons first, so Swehockey team names learned there also name the clubs of older seasons."""
        codes = TeamCodes()
        for s in self.store.seasons(league):
            name = s["name"]
            for stage, ssgt, state, series in stages(s, self.extra_stages(league, s)):
                if state == "closed" and self.store.is_loaded(league, name, stage, "stats"):
                    continue
                if stage not in SITE_STAGES:
                    complete = self.replace_from_swehockey(league, name, stage, series, codes)
                else:
                    complete = self.fill_from_swehockey(league, name, stage, series, codes) if not ssgt else True
                    for kind in (Skater, Goalie) if ssgt else ():
                        try:
                            print(league, name, stage, kind.TABLE, self.save_stats(kind, league, name, ssgt, state, stage), "rows", flush=True)
                        except requests.RequestException as e:
                            complete = False
                            print(league, name, stage, kind.TABLE, "unavailable on the league site:",
                                  e.response.status_code if getattr(e, "response", None) is not None else e, flush=True)
                        time.sleep(self.pause)
                    if ssgt:
                        complete = self.fill_from_swehockey(league, name, stage, series, codes) and complete
                if state == "closed" and complete:
                    self.store.mark_loaded(league, name, stage, "stats")

    def update_champions(self, league: str) -> None:
        """The winner of each closed final (the SM champion for SHL and SDHL, the playoff winner for a Swehockey-only league), looked up
        once (a final with no champion found is final too: 2019/20 had none)."""
        for s in self.store.seasons_without_champion(league):
            league, name = s["league"], s["name"]
            if self.store.is_loaded(league, name, "playoffs", "champion"):
                continue
            if (league, name) in NO_CHAMPION:
                self.store.mark_loaded(league, name, "playoffs", "champion")
                continue
            teams = self.store.league_teams(league, name) or self.store.league_teams(league)  # a cup season has no table: any club of the league
            found = self.champions.find(s, teams, self.final_series(league, name))
            self.store.mark_loaded(league, name, "playoffs", "champion")
            if not found:
                print(league, name, "champion not found", flush=True)
                continue
            tid, finalist = found
            self.store.set_champion(league, name, tid, teams[tid], finalist)
            print(league, name, "champion", teams[tid], flush=True)

    def final_series(self, league: str, season: str) -> tuple[list[int], list[int]]:
        """A Swehockey-only league's separate final series of a season: those named '... Finalen' (the one that decides the league), and
        the final-kind ones (the playoff page's own final comes first). Nothing for the league-site leagues."""
        if league not in SWE_LEAGUES:
            return [], []
        menu = [(r["series_id"], r["name"]) for r in self.store.swe_series(league, season)]
        return [i for i, n in menu if n.endswith("Finalen")], [i for i, n in menu if series_kind(n) == "final" and not n.endswith("Finalen")]

    # ---- games, profiles and game logs
    def fill_team_uuids(self, league: str) -> None:
        """Clubs stored before the uuid column existed get theirs from their seasons' standings (newest first, until none lacks one)."""
        tried: set[tuple[str, str]] = set()
        while True:
            todo = [r for r in self.store.teams_missing_uuid(league) if (r["league"], r["season"]) not in tried]
            if not todo:
                return
            r = todo[0]
            tried.add((r["league"], r["season"]))
            try:
                self.store.save_standings(r["league"], r["season"], self.sites[r["league"]].standings(r["ssgt"]))
            except requests.RequestException as e:
                print(r["league"], r["season"], "team uuids skipped:", repr(e), flush=True)
            time.sleep(self.pause)

    def season_games(self, league: str, season: str, ssgt: str | None, series: list[int], uuids: dict[str, str]) -> list[GameRecord]:
        """A season stage's games with the clubs resolved to team ids: from the league site's games module by club uuid where it
        has one (SHL), else from Swehockey's schedule by club name (SDHL)."""
        if league not in SWE_LEAGUES and self.sites[league].league.has_games and ssgt:
            return [replace(g, home_id=uuids.get(g.home_uuid), away_id=uuids.get(g.away_uuid)) for g in self.sites[league].game_records(ssgt)]
        matcher = TeamMatcher(self.store.league_teams(league, season))
        return [replace(g, home_id=matcher.match(g.home_name), away_id=matcher.match(g.away_name)) for sid in series for g in self.swe.schedule(sid)]

    def import_games(self, league: str) -> None:
        """Every game of each season and stage; closed ones already stored are final, the rest is replaced."""
        uuids = self.store.team_ids_by_uuid()
        for s in self.store.seasons(league):
            name = s["name"]
            for stage, ssgt, state, series in stages(s, self.extra_stages(league, s)):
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

    GAME_LENGTH = 180  # minutes after the start when a Swehockey game with a result is taken as over (its page has no state)

    def sync_fixtures(self, league: str, first: str, last: str | None = None, clubs: set[str] | None = None) -> None:
        """Read the active season's games dated first..last again and replace what is stored for those days: from the clubs' pages on the
        league site (SHL; only `clubs` if given, their uuids) where it has a games module, else from the Swehockey schedule (SDHL and the
        Swehockey-only leagues: Hockeyettan's parent lists both groups, so no duplicates). Clubs get our team ids, for their logos."""
        active = next((s for s in self.store.seasons(league) if "active" in (s["state"], s["playoff_state"])), None)
        if not active:
            return
        try:
            if league not in SWE_LEAGUES and self.sites[league].league.has_games and active["ssgt"]:
                site, uuids = self.sites[league], self.store.team_ids_by_uuid()
                found: dict[str, Fixture] = {}
                for t in site.standings(active["ssgt"]):
                    if clubs is None or t.team_uuid in clubs:
                        found |= site.club_games(t.team_uuid)
                        time.sleep(self.pause)
                fixtures = [replace(f, home_id=uuids.get(f.home_uuid), away_id=uuids.get(f.away_uuid)) for f in found.values()]
            else:
                series = sorted({i for *_, ids in stages(active, self.extra_stages(league, active)) for i in ids})
                matcher = TeamMatcher(self.store.league_teams(league, active["name"]))
                now = local_now()
                fixtures = [self.settle(replace(f, home_id=matcher.match(f.home_name), away_id=matcher.match(f.away_name)), now)
                            for sid in series for f in self.swe.fixtures(sid)]
        except requests.RequestException as e:
            print(league, "fixtures skipped:", repr(e), flush=True)
            return
        fixtures = list(dict.fromkeys(f for f in fixtures if f.played_on >= first and (last is None or f.played_on <= last)))
        self.store.replace_fixtures(league, fixtures, first, last)

    def settle(self, f: Fixture, now: datetime) -> Fixture:
        """A Swehockey game with a result is live until its start plus a game's length, then final."""
        if f.starts is None:
            return f
        start = datetime.fromisoformat(f"{f.played_on}T{f.starts}").replace(tzinfo=now.tzinfo)
        return replace(f, state="final") if f.state == "live" and now >= start + timedelta(minutes=self.GAME_LENGTH) else f

    def import_fixtures(self, league: str) -> None:
        """The daily run: every game of the active season from today on."""
        self.sync_fixtures(league, local_now().date().isoformat())

    def fill_row_clubs(self, league: str) -> None:
        """Give rows without a club uuid (Swehockey rows) their club key, so team pages list those players too: the uuid the site's
        rows give the same team code, otherwise the club of that season's standings whose id is the code or whose name it matches. A code that
        matches no club is left without one and logged."""
        keys = self.store.club_keys()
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

    def import_clubs(self, league: str) -> None:
        """Every club's page data, on each daily run (a club's details change: a new chairman, a new address). A failed club is
        kept as it was and tried again next time."""
        for uuid in self.store.club_uuids(league):
            try:
                self.store.save_club(league, self.sites[league].club(uuid))
            except requests.RequestException as e:
                print(league, uuid, "club page skipped:", repr(e), flush=True)
            time.sleep(self.pause)

    def import_team_stats(self, league: str) -> None:
        """Every club's team totals per season (team pages): a closed season once, the season in progress on every daily run.
        A season whose tables fail is tried again next time."""
        for s in self.store.seasons(league):
            name, ssgt = s["name"], s["ssgt"]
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

    def import_profiles(self, league: str) -> None:
        """Bio and portrait for every player with a uuid that has none stored yet. ponytail: a player the site has no page for
        is asked again on every run; add a 'checked' marker if that gets slow."""
        if league in SWE_LEAGUES:
            return  # Swehockey rows have no player uuid
        for uuid in self.store.missing_profile_ids(league):
            try:
                profile = self.sites[league].profile(uuid)
            except requests.RequestException as e:
                print(league, uuid, "profile skipped:", repr(e), flush=True)
                continue
            if profile:
                self.store.save_profile(league, profile)
            time.sleep(self.pause)

    def import_game_logs(self, league: str) -> None:
        """Game-by-game lines per player and season (leagues whose site serves them): stored once for closed seasons, re-fetched
        while the season is active. ponytail: one request per player and season, so the first run takes hours."""
        if league in SWE_LEAGUES or not self.sites[league].league.has_game_logs:
            return
        for s in self.store.seasons(league):
            name, site = s["name"], self.sites[league]
            for uuid in self.store.players_to_log(league, name, refetch=s["state"] == "active"):
                try:
                    games = site.game_log(uuid, name)
                except requests.RequestException as e:
                    print(league, name, uuid, "game log skipped:", repr(e), flush=True)
                    continue
                self.store.replace_game_log(league, name, uuid, games)
                time.sleep(self.pause)

    # ---- runs
    def series_tables(self, league: str) -> None:
        """The tables of a Swehockey-only league's series read as stages of their own (a qualifier's table). A closed season's table
        is stored once; the others are asked for on every run (an empty page is not stored, so it is asked again: ponytail, a few
        requests a day). A failed fetch is logged and tried on the next run."""
        for s in self.store.seasons(league):
            for stage, _, state, ids in stages(s, self.extra_stages(league, s)):
                if stage in SITE_STAGES:
                    continue
                for sid in ids:
                    if state == "closed" and self.store.has_swe_table(league, s["name"], sid):
                        continue
                    try:
                        rows = self.swe.standings(sid)
                    except requests.RequestException as e:
                        print(league, s["name"], sid, "table skipped:", repr(e), flush=True)
                        continue
                    if rows:
                        self.store.save_swe_table(league, s["name"], sid, rows)
                        print(league, s["name"], sid, len(rows), "table rows", flush=True)
                    time.sleep(self.pause)

    def import_cups(self, league: str) -> None:
        """The playoff and play-out trees of the season the league's landing page shows (the active one, else the newest), read again on every
        run (ponytail: a few requests a day; older seasons keep the tree they last had)."""
        seasons = self.store.seasons(league) if league in SWE_LEAGUES else []
        s = next((x for x in seasons if x["state"] == "active"), max(seasons, key=lambda x: x["name"], default=None))
        for stage, _, _, ids in stages(s, self.extra_stages(league, s)) if s else ():
            for sid in ids if stage in ("playoffs", "playout") else ():
                try:
                    ties = self.swe.cup(sid)
                except requests.RequestException as e:
                    print(league, s["name"], sid, "tree skipped:", repr(e), flush=True)
                    continue
                if ties:
                    self.store.save_cup(league, s["name"], sid, ties)
                    print(league, s["name"], sid, len(ties), "ties", flush=True)
                time.sleep(self.pause)

    def league_standings(self, league: str) -> None:
        """Each season's table from the league site (Swehockey where the site has none): a closed season once, the season in progress
        on every run. A failed fetch is logged and tried again on the next refresh."""
        for s in self.store.seasons(league):
            if s["state"] == "closed" and self.store.has_standings(league, s["name"]):
                continue
            try:
                rows = self.sites[league].standings(s["ssgt"]) if s["ssgt"] else []
                if not rows and s["swe_regular"] and s["state"] == "closed":  # the site has no table (SDHL 2011/12-2015/16)
                    rows = self.swehockey_standings(league, s["name"], s["swe_regular"])
            except requests.RequestException as e:
                print(league, s["name"], "standings skipped:", repr(e), flush=True)
                continue
            self.store.save_standings(league, s["name"], rows)
            print(league, s["name"], len(rows), "teams", flush=True)
            time.sleep(self.pause)  # be polite

    def import_league(self, league: str) -> None:
        """One league's whole refresh, the unit a queued job runs: its seasons and their tables, then the logos, stats, games, clubs,
        profiles and logs of those seasons. Each step reads and writes only this league, so instances can run different leagues at once.
        Marks the refresh done; if a step raises, the mark stays unset and the league is queued again later."""
        if league in SWE_LEAGUES:
            self.import_swe_league(league)
        else:
            self.discover_seasons(league)
            self.discover_swehockey(league)
            self.league_standings(league)
        self.import_club_logos(league)
        self.fetch_logos(league)
        self.fix_grey_colours(league)
        self.refresh_summaries(league)
        self.series_tables(league)
        self.import_cups(league)
        self.update_champions(league)
        self.fill_team_uuids(league)
        self.fill_row_clubs(league)
        self.import_games(league)
        self.import_fixtures(league)
        self.import_team_stats(league)
        self.import_clubs(league)
        self.import_profiles(league)
        self.import_game_logs(league)
        self.store.set_state(refresh_key(league))
        self.notify_frontend(league)


class Worker:
    """One importer instance. It queues the league refreshes that are due (never refreshed, or a day old), then takes queued leagues
    one at a time. Any number of instances share the queue in Postgres (db.Store.enqueue / claim_job): a league is queued at most once
    while open, and each job goes to one instance, so several leagues import in parallel."""

    def __init__(self, importer: Importer, name: str, now=lambda: datetime.now(timezone.utc), poll: float = POLL_SECONDS) -> None:
        self.importer, self.store, self.name, self.now, self.poll = importer, importer.store, name, now, poll
        self.scheduled_at: datetime | None = None

    def queue(self, leagues: list[str]) -> None:
        """Queue the named leagues now (the `queue` command line); unknown names are refused."""
        for league in leagues:
            if league not in ALL_LEAGUES:
                raise SystemExit(f"unknown league {league!r}; one of: {', '.join(ALL_LEAGUES)}")
            self.store.enqueue(league)

    def schedule(self) -> None:
        """Queue every league whose refresh is due. Looked at once an hour; instances may all do it, the queue holds each league once."""
        now = self.now()
        if self.scheduled_at and now - self.scheduled_at < SCHEDULE_EVERY:
            return
        self.scheduled_at = now
        for league in ALL_LEAGUES:
            if refresh_due(self.store.get_state(refresh_key(league)), now):
                self.store.enqueue(league)

    def work_once(self) -> bool:
        """Run one queued league. False if nothing was queued. A failed league is marked failed; the others are not affected."""
        job = self.store.claim_job(self.name)
        if job is None:
            return False
        league = job["league"]
        print(self.name, "start", league, flush=True)
        try:
            self.importer.import_league(league)
        except Exception as e:
            self.store.finish_job(job["id"], repr(e))
            print(self.name, "failed", league, repr(e), flush=True)
        else:
            self.store.finish_job(job["id"], None)
            print(self.name, "done", league, flush=True)
        return True

    def run(self) -> None:
        """Forever: queue what is due, then run queued leagues; sleep when the queue is empty."""
        while True:
            self.schedule()
            if not self.work_once():
                time.sleep(self.poll)


LIVE_SECONDS = int(os.environ.get("LIVE_SYNC_SECONDS", "120"))   # how often a league's games are read while any is on
LIVE_WINDOW = 300                                                # minutes after a game's start we keep reading it: a postponed game never ends


class LiveSync:
    """Keeps today's games of one league current. Every `interval` seconds it looks at the stored fixtures of today and, while one has
    started and is not final (until it is over, or LIVE_WINDOW has passed), reads that league's games again, so the banner shows the live
    score; a later game starts the next round of reads, and between games nothing is fetched. Each league has its own LiveSync (own thread
    and connection), so a league never waits for another or for the full refreshes; the session lock `live:<league>` lets only one
    importer instance run a league's. It also loads the whole schedule when none is stored (a fresh start, or playoff games published
    since the daily refresh), looking again at most once an hour, so the banner never waits for a league's next full refresh."""

    def __init__(self, importer: Importer, league: str, interval: float = LIVE_SECONDS, now=local_now) -> None:
        self.importer, self.store, self.league, self.interval, self.now = importer, importer.store, league, interval, now
        self.looked: datetime | None = None  # when the schedule was last looked for

    @staticmethod
    def due(fixtures: list[Fixture], now: datetime) -> bool:
        minute = now.hour * 60 + now.minute
        return any(f.state != "final" and f.start_minute is not None and f.start_minute <= minute < f.start_minute + LIVE_WINDOW for f in fixtures)

    def tick(self) -> bool:
        """Read today's games if one is on (True); else, if no game is stored from today on, load the whole schedule (at most hourly)."""
        now = self.now()
        today = now.date().isoformat()
        rows = self.store.fixtures_on(self.league, today)
        if not self.due(rows, now):
            if self.looked is None or now - self.looked >= timedelta(hours=1):
                self.looked = now
                if not self.store.fixtures_from(self.league, today):
                    self.importer.sync_fixtures(self.league, today)
            return False
        ids = [i for f in rows for i in (f.home_id, f.away_id)]
        clubs = {self.store.team_uuid(i) for i in ids} if all(ids) else None  # only the clubs playing today (all of them if one is unknown)
        self.importer.sync_fixtures(self.league, today, today, clubs)
        return True

    def run(self) -> None:
        while True:
            try:
                if self.store.try_lock(f"live:{self.league}"):
                    self.tick()
            except Exception as e:  # a failed read must not end the league's scheduler
                print(self.league, "live sync failed:", repr(e), flush=True)
            time.sleep(self.interval)


def live_leagues() -> list[str]:
    """The leagues with a banner of their own: every league but a Hockeyettan-style group that only lives on under its parent."""
    return [k for k in ALL_LEAGUES if not (k in SWE_LEAGUES and SWE_LEAGUES[k].parent)]


def instance_name() -> str:
    return f"{socket.gethostname()}-{os.getpid()}"


if __name__ == "__main__":
    # `python importer.py` runs a worker (one per container; scale the service for more). `python importer.py queue shl sdhl` queues
    # those leagues' refreshes for the workers to pick up.
    if sys.argv[1:2] == ["queue"]:
        Worker(Importer.connect(), instance_name()).queue(sys.argv[2:])
    else:
        for league in live_leagues():  # one scheduler per league, each with its own connection
            threading.Thread(target=lambda lg=league: LiveSync(Importer.connect(), lg).run(), name=f"live-{league}", daemon=True).start()
        Worker(Importer.connect(), instance_name()).run()
