"""Plain data the app passes around: leagues, games, season ids, standings and player stat rows. No I/O and no database
access here, so every class is unit-testable. Insert SQL for the stat rows is generated from the dataclass fields."""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import ClassVar


def mmss_to_seconds(v: str | None) -> int | None:
    """'18:58' -> 1138 (ice time per game and minutes played are both shown this way)."""
    return int(v.split(":")[0]) * 60 + int(v.split(":")[1]) if v and ":" in v else None


@dataclass(frozen=True)
class League:
    """One league's site. The two share one API shape, but shl.se uses the 'statnet' data provider and sdhl.se 'impleo'."""
    key: str
    site: str
    provider: str
    series: str
    min_seasons: int      # fewer parsed seasons than this means the page layout probably changed
    has_games: bool       # impleo has no games module
    has_hits: bool        # SDHL's feed reports zero hits and blocked shots for everyone, so they are stored as NULL

    @property
    def api(self) -> str:
        return f"{self.site}/api/statistics-v2"

    def club_id(self, info: dict) -> str:
        """The stable club key. SHL's teamId never changes; SDHL gives every club a new teamId each season, but its
        teamInfo.teamUuid stays the same across seasons (checked: Luleå/MSSK 2016/17 and 2026/27)."""
        return str(info["teamInfo"]["teamUuid"]) if self.key == "sdhl" else str(info["teamId"])


LEAGUES = {
    "shl": League("shl", "https://www.shl.se", "statnet", "SHL", 40, True, True),
    "sdhl": League("sdhl", "https://www.sdhl.se", "impleo", "SDHL", 10, False, False),
}


@dataclass(frozen=True)
class Game:
    """One played game; the shape both shl.se's games module and Swehockey's pages are turned into."""
    date: str
    home: str | None
    away: str | None
    hg: int
    ag: int

    @property
    def named(self) -> bool:
        """shl.se lists some seasons' games without team names."""
        return bool(self.home and self.away and self.home != self.away)

    def margin(self, team: str) -> int:
        return self.hg - self.ag if team == self.home else self.ag - self.hg

    @classmethod
    def from_site(cls, g: dict) -> Game:
        return cls(g["startDateTime"], g["homeTeamName"], g["awayTeamName"], g["homeTeamResult"], g["awayTeamResult"])


@dataclass
class SeasonIds:
    """A season's ids on the league site: regular season and playoffs (each an ssgt id with its state)."""
    name: str
    ssgt: str | None = None
    state: str | None = None
    playoff_ssgt: str | None = None
    playoff_state: str | None = None

    def add(self, game_type: str, ssgt: str, state: str) -> None:
        if game_type == "regular":
            self.ssgt, self.state = ssgt, state
        elif game_type == "playoff":
            self.playoff_ssgt, self.playoff_state = ssgt, state


class SeasonCatalog:
    """Collects season × game-type records into one SeasonIds per season."""

    def __init__(self) -> None:
        self._by_name: dict[str, SeasonIds] = {}

    def add(self, name: str, game_type: str, ssgt: str, state: str) -> None:
        self._by_name.setdefault(name, SeasonIds(name)).add(game_type, ssgt, state)

    def seasons(self) -> list[SeasonIds]:
        """A season the site knows only from its playoffs (SDHL 2013/14, 2015/16) takes the playoffs' state."""
        return [replace(s, state=s.state or s.playoff_state) for s in self._by_name.values() if s.ssgt or s.playoff_ssgt]


@dataclass(frozen=True)
class Standing:
    """One team's row of a season's table."""
    team: str
    team_id: str
    rank: int
    gp: int | None = None
    w: int | None = None
    otw: int | None = None
    l: int | None = None
    otl: int | None = None
    gf: int | None = None
    ga: int | None = None
    pts: int | None = None
    logo: str | None = None

    @classmethod
    def from_api(cls, league: League, x: dict) -> Standing:
        return cls(x["info"]["code"].strip(), league.club_id(x["info"]), x["Rank"], x["GP"], x["W"], x["OTW"], x["L"], x["OTL"],
                   x["G"], x["GA"], x["Points"], x["info"]["teamInfo"].get("teamMedia"))


def _team(x: dict) -> str:
    return (x["info"].get("team") or {}).get("code") or x["info"].get("teamCode") or "?"


class _Stat:
    """Base of the stat row dataclasses: the column list and the INSERT come from the fields, so a new stat is one line."""
    TABLE: ClassVar[str]

    @classmethod
    def columns(cls) -> tuple[str, ...]:
        return tuple(f.name for f in fields(cls))  # type: ignore[arg-type]

    def values(self) -> tuple:
        return tuple(getattr(self, c) for c in self.columns())

    @classmethod
    def insert_sql(cls) -> str:
        cols = ("league", "season", "stage") + cls.columns()
        return f"INSERT INTO {cls.TABLE} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) ON CONFLICT DO NOTHING"


@dataclass(frozen=True)
class Skater(_Stat):
    TABLE: ClassVar[str] = "player_stat"
    player_name: str
    team_code: str
    player_uuid: str | None = None
    gp: int | None = None
    tp: int | None = None
    g: int | None = None
    a: int | None = None
    pim: int | None = None
    gwg: int | None = None
    ppg: int | None = None
    sog: int | None = None
    hits: int | None = None
    bks: int | None = None
    plus: int | None = None
    minus: int | None = None
    plus_minus: int | None = None
    toi_seconds: int | None = None

    @classmethod
    def from_api(cls, league: League, x: dict) -> Skater:
        i = x["info"]
        return cls(i["fullName"].strip(), _team(x), i.get("uuid"), x["GP"], x["TP"], x["G"], x["A"], x["PIM"], x["GWG"], x["PPG"], x["SOG"],
                   x["Hits"] if league.has_hits else None, x["BkS"] if league.has_hits else None,
                   x["Plus"], x["Minus"], x["PlusMinus"], mmss_to_seconds(x.get("TOI_GP")))

    @classmethod
    def from_swehockey(cls, x, team_code: str) -> Skater:
        """From a swehockey.SweSkater."""
        return cls(x.name, team_code, None, x.gp, x.tp, x.g, x.a, x.pim, x.gwg, x.ppg, x.sog, plus=x.plus, minus=x.minus, plus_minus=x.plus_minus)


@dataclass(frozen=True)
class Goalie(_Stat):
    TABLE: ClassVar[str] = "goalie_stat"
    player_name: str
    team_code: str
    player_uuid: str | None = None
    gp: int | None = None
    gpi: int | None = None
    svs: int | None = None
    ga: int | None = None
    w: int | None = None
    t: int | None = None
    l: int | None = None
    so: int | None = None
    mip_seconds: int | None = None
    valid_ranking: bool = False

    @classmethod
    def from_api(cls, league: League, x: dict) -> Goalie:
        i = x["info"]
        return cls(i["fullName"].strip(), _team(x), i.get("uuid"), x["GP"], x["GPI"], x["SVS"], x["GA"], x["W"], x["T"], x["L"], x["SO"],
                   mmss_to_seconds(x["MIP"]), bool(x.get("ValidRanking")))

    @classmethod
    def from_swehockey(cls, x, team_code: str) -> Goalie:
        """From a swehockey.SweGoalie (it has no ties column)."""
        return cls(x.name, team_code, None, x.gp, x.gpi, x.svs, x.ga, x.w, None, x.l, x.so, x.mip, x.ranked)
