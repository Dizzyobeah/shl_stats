"""One league's site (shl.se or sdhl.se): the statistics API behind its pages. The HTTP client is injectable, so tests use a fake."""
import json
import re

import requests

from models import Game, Goalie, League, SeasonCatalog, SeasonIds, Skater, Standing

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

    def summary(self, kind: str, ssgt: str, state: str) -> list[dict]:
        """One season's rows from a summary table behind the stats pages: 'players_summary' or 'goalkeepers_summary'.
        Seasons before the stats exist return an empty list; a server error raises requests.HTTPError."""
        data = self._get(f"{self.league.api}/stats-info/{kind}", 60, params={
            "ssgtUuid": ssgt, "moduleType": kind.split("_", 1)[1], "count": 5000, "provider": self.league.provider, "state": state}).json()
        return data[0]["stats"] if data else []

    def skaters(self, ssgt: str, state: str) -> list[Skater]:
        return [Skater.from_api(self.league, x) for x in self.summary("players_summary", ssgt, state)]

    def goalies(self, ssgt: str, state: str) -> list[Goalie]:
        return [Goalie.from_api(self.league, x) for x in self.summary("goalkeepers_summary", ssgt, state)]

    def games(self, ssgt: str) -> list[Game]:
        """Played games of one season and game type from the site's games module."""
        data = self._get(f"{self.league.api}/stats-info/games_games", 60, params={
            "ssgtUuid": ssgt, "moduleType": "games", "count": 5000, "provider": self.league.provider, "state": "closed"}).json()
        return [Game.from_site(g) for g in (data[0]["games"].values() if data else []) if g.get("played")]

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
