"""One league's site (shl.se or sdhl.se): the statistics API behind its pages. The HTTP client is injectable, so tests use a fake."""
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from models import ClubInfo, Fixture, Game, GameRecord, Goalie, GoalieGame, League, PlayerProfile, SeasonCatalog, SeasonIds, Skater, SkaterGame, Standing, TeamSeason

HEADERS = {"User-Agent": "hockey-stats/0.1"}
STANDINGS_PAGE = "https://www.shl.se/game-stats/standings/standings"


def parse_seasons(html: str) -> list[SeasonIds]:
    """The standings page embeds every season's ssgt in its window.__INITIAL_STATE__ script, a minified IIFE:
    `(function(a,b,..){...state:a,ssgtUuid:b...}(arg_a,arg_b,..))`. Zip params with args and read the season records
    for SHL's regular seasons and playoffs."""
    script = next(m for m in re.findall(r"<script[^>]*>(.*?)</script>", html, re.S) if "ssgtUuid" in m and "__INITIAL_STATE__" in m)
    m = re.match(r"\s*window\.__INITIAL_STATE__=\(function\(([^)]*)\)\{", script)
    i = script.rfind("}(")
    args = script[i + 2:].rstrip().rstrip(";")[:-2]
    args = re.sub(r'(?<![\w"])(?:void 0|Array\(\d+\))', "null", args)
    env = dict(zip(m.group(1).split(","), json.loads("[" + args + "]")))
    w = r"([\w$]+)"  # minified names can contain $
    rec = re.compile(r"\{state:" + w + r",ssgtUuid:" + w + r",gameType:\{uuid:" + w + r",code:" + w + r",deleted:[\w$]+,name:[\w$]+\},season:\{uuid:" + w
                     + r",code:" + w + r",deleted:[\w$]+,name:" + w + r"\},series:\{uuid:" + w + r",code:" + w)
    catalog = SeasonCatalog()
    for g in rec.findall(script[m.end():i]):
        state, ssgt, _, game, _, _, name, _, series = (env.get(x, x) for x in g)
        if series == "SHL":
            catalog.add(name, game, ssgt, state)
    return catalog.seasons()


class LeagueSite:
    def __init__(self, league: League, http=requests) -> None:
        self.league, self.http = league, http

    def _get(self, url: str, timeout: int = 30, **params):
        r = self.http.get(url, timeout=timeout, headers=HEADERS, **params)
        r.raise_for_status()
        return r

    def standings(self, ssgt: str) -> list[Standing]:
        data = self._get(f"{self.league.api}/league-standings", params={"ssgtUuid": ssgt}).json()
        if not isinstance(data, dict):  # no table for this season: SDHL 2014/15 answers with []
            return []
        return [Standing.from_api(self.league, x) for x in data["leagueStandings"]]

    def _summary(self, kind: str, ssgt: str, state: str, team: str | None = None) -> dict:
        params = {"ssgtUuid": ssgt, "moduleType": kind.split("_", 1)[1], "count": 5000, "provider": self.league.provider, "state": state}
        data = self._get(f"{self.league.api}/stats-info/{kind}", 60, params=params | ({"teamUuid": team} if team else {})).json()
        return data[0] if data else {"stats": []}

    def summary(self, kind: str, ssgt: str, state: str) -> list[dict]:
        """One season's rows from a summary table behind the stats pages: 'players_summary' or 'goalkeepers_summary'.
        Seasons before the stats exist return an empty list; a server error raises requests.HTTPError."""
        return self._summary(kind, ssgt, state)["stats"]

    def athlete_summary(self, kind: str, ssgt: str, state: str) -> list[dict]:
        """`summary` for players: each row's `info` also gets `athleteId`, the numeric id the response lists the athlete under (old
        seasons have no uuid, only this id; None where the name cannot be told apart)."""
        data = self._summary(kind, ssgt, state)
        rows = data["stats"]
        by_name = self._athlete_ids(data)
        clubs: dict[str, dict] = {}
        for r in rows:
            name = r["info"]["fullName"].strip()
            ids = by_name.get(name, [])
            if len(ids) > 1:  # namesakes: the same table for one club names that club's athletes only
                team = r["info"].get("team", {}).get("uuid")
                if team not in clubs:
                    clubs[team] = self._athlete_ids(self._summary(kind, ssgt, state, team)) if team else {}
                ids = clubs[team].get(name, [])
            if len(ids) > 1:  # still two (a forward and a goalie of one club): the position tells them apart
                ids = [i for i in ids if i[1] == r["info"].get("position")]
            r["info"]["athleteId"] = ids[0][0] if len(ids) == 1 else None
        return rows

    @staticmethod
    def _athlete_ids(data: dict) -> dict[str, list[tuple[str, str | None]]]:
        """Name -> (id, position) of the athletes of a summary response (its `players` map, keyed by the numeric id)."""
        out: dict[str, list[tuple[str, str | None]]] = {}
        for key, p in (data.get("players") or {}).items():
            out.setdefault(f"{p.get('firstName', '')} {p.get('lastName', '')}".strip(), []).append((str(key), p.get("position")))
        return out

    def skaters(self, ssgt: str, state: str) -> list[Skater]:
        return [Skater.from_api(self.league, x) for x in self.athlete_summary("players_summary", ssgt, state)]

    def goalies(self, ssgt: str, state: str) -> list[Goalie]:
        return [Goalie.from_api(self.league, x) for x in self.athlete_summary("goalkeepers_summary", ssgt, state)]

    def _games_module(self, ssgt: str) -> dict:
        data = self._get(f"{self.league.api}/stats-info/games_games", 60, params={
            "ssgtUuid": ssgt, "moduleType": "games", "count": 5000, "provider": self.league.provider, "state": "closed"}).json()
        return data[0] if data else {"games": {}, "stats": []}

    def games(self, ssgt: str) -> list[Game]:
        """Played games of one season and game type from the site's games module."""
        return [Game.from_site(g) for g in self._games_module(ssgt)["games"].values() if g.get("played")]

    def game_records(self, ssgt: str) -> list[GameRecord]:
        """The same games with venue, attendance and how they were decided (the clubs still by uuid)."""
        module = self._games_module(ssgt)
        rows = {r["info"]["gameId"]: r for r in module["stats"]}
        return [GameRecord.from_site(g, rows[g["id"]]) for g in module["games"].values() if g.get("played") and g["id"] in rows]

    def club_games(self, team_uuid: str) -> dict[str, Fixture]:
        """A club's games to come and played (sports-v2/upcoming-games and played-games), by game uuid, with the score and whether the
        game is 'pre-game' (scheduled), 'post-game' (final) or anything else (live). `startDateTime` is UTC (shl.se's weekday games start
        at 18:00Z in winter: 19:00 in Sweden), so the date and start are Swedish time, summer and winter time included."""
        out = {}
        for ep, key in (("upcoming-games", "upcomingGames"), ("played-games", "playedGames")):
            data = self._get(f"{self.league.site}/api/sports-v2/{ep}/{team_uuid}", params={"gamePlace": ""}).json()
            for g in data.get(key, []):
                h, a, state = g["homeTeamInfo"], g["awayTeamInfo"], {"pre-game": "scheduled", "post-game": "final"}.get(g["state"], "live")
                goals = lambda t: int(t["score"]) if str(t.get("score")).isdigit() else None
                start = datetime.fromisoformat(g["startDateTime"].replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Stockholm"))
                out[g["uuid"]] = Fixture(start.date().isoformat(), start.strftime("%H:%M"), h["names"]["short"], a["names"]["short"], (g.get("venueInfo") or {}).get("name"),
                                         goals(h), goals(a), state, "so" if g.get("shootout") else "ot" if g.get("overtime") else None,
                                         home_uuid=h["uuid"], away_uuid=a["uuid"])
        return out

    def club(self, team_uuid: str) -> ClubInfo:
        """The club page's data (sports-v2/teams: founding, titles, address, contacts, staff, website)."""
        x = self._get(f"{self.league.site}/api/sports-v2/teams/{team_uuid}").json()
        return ClubInfo.from_api(self.league, x)

    TEAM_TABLES = ("teams_result", "teams_shotsForward", "teams_shotsAgainst", "teams_powerplay", "teams_penaltyKilling", "teams_faceoff")

    def team_seasons(self, season: str, ssgt: str, state: str) -> list[TeamSeason]:
        """Every club's team totals of a season: the site's team tables, merged by club uuid (both leagues serve all six).
        Not the team page's endpoints: those ignore the season and always answer for the current one."""
        merged: dict[str, dict] = {}
        for table in self.TEAM_TABLES:
            for x in self.summary(table, ssgt, state):
                merged.setdefault(x["info"]["uuid"], {}).update({k: v for k, v in x.items() if k != "info"})
        return [TeamSeason.from_row(season, uuid, row) for uuid, row in merged.items()]

    def profile(self, uuid: str) -> PlayerProfile | None:
        """A player's bio and portrait; None for a player the site has no page for."""
        try:
            return PlayerProfile.from_api(self._get(f"{self.league.api}/athlete/profile-page", params={
                "athleteUuid": uuid, "playerUuid": uuid, "provider": self.league.provider}).json())
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return None
            raise

    def game_log(self, uuid: str, season: str) -> list[SkaterGame] | list[GoalieGame]:
        """One player's game-by-game lines for a season ('2025/2026'), regular season and playoffs. A goalie's log has other columns."""
        data = self._get(f"{self.league.api}/athlete/playerProfile_seasonGameLog", params={
            "athleteUuid": uuid, "playerUuid": uuid, "provider": self.league.provider, "season": season[:4]}).json()
        page = data[0] if data else {}
        kind = GoalieGame if "GPI" in {c["name"] for c in page.get("dataColumns", [])} else SkaterGame
        return [kind.from_log(uuid, row) for row in page.get("stats", [])]

    def layout_seasons(self) -> list[SeasonIds]:
        """Seasons (regular and playoff ids) from the API's layout-info (SDHL has no standings page to parse)."""
        data = self._get(f"{self.league.api}/layout-info", params={"statisticsType": "players", "currentLocale": "en"}).json()
        entries = next(x for x in data if x["provider"] == self.league.provider)["originalSeasonSeriesGameTypeTeams"]
        catalog = SeasonCatalog()
        for e in entries:
            if e["series"]["code"] == self.league.series:
                catalog.add(e["season"]["name"], e["gameType"]["code"], e["ssgtUuid"], e["state"])
        return catalog.seasons()

    def discover(self, active_ssgt: str | None) -> list[SeasonIds]:
        """Every season the site lists: SHL from its standings page (reached through the season in progress), SDHL from layout-info."""
        if self.league.key != "shl":
            return self.layout_seasons()
        if active_ssgt is None:
            raise ValueError("no season in progress to reach the standings page through")
        page = self._get(STANDINGS_PAGE, params={"count": 25, "state": "active", "ssgtUuid": active_ssgt, "moduleType": "standings", "provider": "statnet"})
        return parse_seasons(page.text)
