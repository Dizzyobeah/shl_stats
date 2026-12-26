"""Plain data the app passes around: leagues, games, season ids, standings and player stat rows. No I/O and no database
access here, so every class is unit-testable. Insert SQL for the stat rows is generated from the dataclass fields."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, fields, replace
from datetime import datetime
from typing import ClassVar
from zoneinfo import ZoneInfo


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
    has_game_logs: bool   # sdhl.se serves player profiles but empty game logs

    @property
    def api(self) -> str:
        return f"{self.site}/api/statistics-v2"

    def club_id(self, info: dict) -> str:
        """The stable club key. SHL's teamId never changes; SDHL gives every club a new teamId each season, but its
        teamInfo.teamUuid stays the same across seasons (checked: Luleå/MSSK 2016/17 and 2026/27)."""
        return str(info["teamInfo"]["teamUuid"]) if self.key == "sdhl" else str(info["teamId"])


LEAGUES = {
    "shl": League("shl", "https://www.shl.se", "statnet", "SHL", 40, True, True, True),
    "sdhl": League("sdhl", "https://www.sdhl.se", "impleo", "SDHL", 10, False, False, False),
}


def pick_series(options: list[tuple[str, str]], regular: re.Pattern, playoff: re.Pattern | None) -> dict[str, int | None]:
    """The regular-season and playoff series ids among one season's series menu ([(path, name)]): the first name each pattern matches."""
    out: dict[str, int | None] = {"regular": None, "playoff": None}
    for path, name in options:
        for stage, rx in (("regular", regular), ("playoff", playoff)):
            if rx and out[stage] is None and path.startswith("/") and rx.match(name):
                out[stage] = int(path.rstrip("/").rsplit("/", 1)[1])
    return out


# stats.swehockey.se/District/<slug>: the clubs of each district (landskap), grouped by the federation's four regions as in its Clubs menu.
REGIONS = {
    "Region Syd": {"Blekinge": "Blekinge", "Bohuslän-Dals": "BohuslanDals", "Göteborg": "Goteborg", "Skåne": "Skane", "Småland": "Smaland",
                   "Västergötland": "Vastergotland", "Östergötland": "Ostergotland"},
    "Region Väst": {"Dalarna": "Dalarna", "Gästrikland": "Gastrikland", "Hälsingland": "Halsingland", "Värmland": "Varmland",
                    "Västmanland": "Vastmanland", "Örebro": "Orebro"},
    "Region Öst": {"Gotland": "Gotland", "Stockholm": "Stockholm", "Södermanland": "Sodermanland", "Uppland": "Uppland"},
    "Region Norr": {"Jämtl. Härjedalen": "JamtlHarjedalen", "Medelpad": "Medelpad", "Norrbotten": "Norrbotten", "Västerbotten": "Vasterbotten",
                    "Ångermanland": "Angermanland"},
}


@dataclass(frozen=True)
class DistrictClub:
    """A club on a district page: its name there (often shorter than in a league table: 'Piteå'), logo url, landskap and region."""
    name: str
    logo: str
    landskap: str
    region: str


@dataclass(frozen=True)
class SweLeague:
    """A league only stats.swehockey.se has: no league site, no player ids; logos come from the district pages. `entry` is any of its series pages (its season menu
    lists every season); `regular` and `playoff` match the names of the series to read among a season's series, so a season without a
    regular-season match (a league that did not exist yet, or had other groups) is not imported. Groups with separate tables are separate leagues."""
    key: str
    label: str
    title: str
    since: str            # the first season read, '2005/06'
    entry: str
    regular: re.Pattern
    playoff: re.Pattern | None = None
    extra_kinds: tuple[str, ...] = ()  # series kinds read as stages of their own (see extra_series)
    parent: str | None = None  # the league whose submenu this one is listed in (Hockeyettan's legacy groups)
    playoff_seasons: bool = False  # a season with a playoff series but no regular series is read too (U19 Dam's cups before 2026/27)
    series_menu: bool = True  # a 'Series menu' section; off where the menu is kept as SHL's (Hockeyettan). Its data stays either way

    @property
    def heading(self) -> str:
        return f"{self.title}, {self.since} → now"

    def series(self, options: list[tuple[str, str]]) -> dict:
        """The regular and playoff ids, and `series`: every series of the season's menu [(id, name)], whatever it is (see SERIES_KINDS)."""
        every = [(int(p.rstrip("/").rsplit("/", 1)[1]), n) for p, n in options if p.startswith("/")]
        return pick_series(options, self.regular, self.playoff) | {"series": every}


def _swe(key: str, label: str, title: str, since: str, entry: int, regular: str, playoff: str | None = None, extra_kinds: tuple[str, ...] = (),
         parent: str | None = None, series_menu: bool = True, playoff_seasons: bool = False) -> SweLeague:
    return SweLeague(key, label, title, since, f"/ScheduleAndResults/Overview/{entry}", re.compile(regular, re.I),
                     re.compile(playoff, re.I) if playoff else None, extra_kinds, parent, playoff_seasons=playoff_seasons, series_menu=series_menu)


# What a series of a season's menu is, by name (first match wins). HockeyAllsvenskan's menu changed often: until 2008/09 "Playoff till
# Kvalserien" and "Kval till HockeyAllsvenskan", 2010-12 "Förkval till Kvalserien", 2012-14 "PlayOff-serien", 2014/15-2019/20 "Slutspelsserien"
# (in 2016/17 "Slutspel inför Direktkval till SHL"), a final, "Direktkval till SHL" with its "Play Off inför direktkval", and since 2020/21
# "Slutspel HockeyAllsvenskan" and "Play Out". The kinds are shown on the season and series pages.
SERIES_KINDS = (
    ("final", re.compile(r"(HockeyAllsvenska finalen|Final\b.*HockeyAllsvensk|Finalen)", re.I)),
    ("direktkval_playoff", re.compile(r"(Play ?Off inför direktkval|Slutspel inför Direktkval)", re.I)),
    ("direktkval", re.compile(r".*direktkval", re.I)),
    ("playoff", re.compile(r"(Slutspel HockeyAllsvenskan|(HA )?Slutspelsserien|PlayOff-serien|Playoff till Kvalserien|Slutspel Hockeyettan|Hockeyettan Slutspel (Norra|Södra|Finalen)|(NDHL|Dam HockeyAllsvenskan|U19 Dam( Nationell)?|U19 SM) Slutspel|Damjuniorslutspelet( \(1-4 och 5-8\))?|U20 Cupen Slutspel|Juniorcupen Slutspel)$", re.I)),
    ("playout", re.compile(r"Play Out", re.I)),
    ("qualification", re.compile(r"(Kval till|Förkval (till|inför|&)|Kvalserien)", re.I)),
    ("regular", re.compile(r"(HockeyAllsvenskan|Allsvenskan.*|SuperAllsvenskan|(ATG )?Hockey ?ettan (Norra|Södra)|(NDHL|Dam HockeyAllsvenskan|U19 Dam Nationell) (Norra|Södra))$", re.I)),
)
SERIES_KIND_LABEL = {"regular": "Regular season", "playoff": "Playoffs", "final": "Final", "direktkval": "Direct qualification to SHL",
                     "direktkval_playoff": "Play-off for direct qualification to SHL", "playout": "Play out", "qualification": "Qualification",
                     "other": "Other"}


def series_kind(name: str) -> str:
    return next((kind for kind, rx in SERIES_KINDS if rx.match(name)), "other")


def extra_series(menu: list[tuple[int, str]], kinds: tuple[str, ...], taken: set[int]) -> dict[str, list[int]]:
    """The series of a season's menu [(id, name)] read as stages of their own: grouped by kind, in menu order, for the kinds a league
    reads. A series already read as regular season or playoffs (`taken`) is left out."""
    out: dict[str, list[int]] = {}
    for sid, name in menu:
        kind = series_kind(name)
        if kind in kinds and sid not in taken:
            out.setdefault(kind, []).append(sid)
    return out


# ponytail: Division 1 A-F (before 2014/15), the playoffs of the two-group leagues (one series
# for both groups) and the older U19 cups are not read; add a SweLeague (or a playoff pattern) for any of them.
SWE_LEAGUES = {lg.key: lg for lg in (
    _swe("hockeyallsvenskan", "HockeyAllsvenskan", "HockeyAllsvenskan (men, tier 2)", "2005/06", 20962, r"HockeyAllsvenskan$",
         r"(Slutspel HockeyAllsvenskan|(HA )?Slutspelsserien|Slutspel inför Direktkval till SHL|PlayOff-serien|Playoff till Kvalserien)$",
         extra_kinds=("final", "direktkval", "direktkval_playoff", "playout", "qualification")),
    # ponytail: Norra and Södra are one league: Norra is the regular season here, Södra is read as a second regular series (extra_kinds), and a
    # season without both groups is not read (swehockey.league_seasons)
    _swe("hockeyettan", "Hockeyettan", "Hockeyettan (men, tier 3; Norra and Södra as one)", "2014/15", 21043, r"(ATG )?Hockey ?ettan Norra$",
         r"(Slutspel Hockeyettan|Hockeyettan Slutspel Norra)$", extra_kinds=("playout", "regular", "playoff"), series_menu=False),
    # Hockeyettan's groups as they were played, each a league of its own, listed under Hockeyettan (parent)
    *(_swe(f"hockeyettan_{k}", f"Hockeyettan {g}", f"Hockeyettan {g} (men, tier 3; legacy)", "2014/15", 21043, rf"(ATG )?Hockey ?ettan {g}$", parent="hockeyettan")
      for k, g in (("norra", "Norra"), ("sodra", "Södra"), ("ostra", "Östra"), ("vastra", "Västra"))),
    # NDHL and U19 Dam are built like Hockeyettan: Norra and Södra as one league, each group also a legacy league under it
    *(item for key, label, title, since, entry, name, groups, playoff, qual in (
        ("ndhl", "NDHL", "NDHL (women, tier 2; Norra and Södra as one; Dam HockeyAllsvenskan until 2026)", "2021/22", 20958, r"(NDHL|Dam HockeyAllsvenskan)", {"norra": 20958, "sodra": 20959},
         r"(NDHL|Dam HockeyAllsvenskan) Slutspel$", ("qualification",)),  # before 2025/26 only the qualifier to the SDHL was played
        ("u19", "U19 Dam", "U19 Dam Nationell (women, juniors; Norra and Södra as one)", "2021/22", 21000, r"U19 Dam Nationell", {"norra": 21000, "sodra": 21001},
         r"(U19 (Dam( Nationell)?|SM) Slutspel|Damjuniorslutspelet( \(1-4 och 5-8\))?|U20 Cupen Slutspel|Juniorcupen Slutspel)$", ()),
        # ponytail: before 2026/27 the juniors played cups, read as playoffs only (the regional cup series are not read); 2026/27's own
        # playoff name is not known yet
    ) for item in (
        _swe(key, label, title, since, entry, rf"{name} Norra$", playoff, extra_kinds=("regular",) + qual, series_menu=False, playoff_seasons=key == "u19"),
        *(_swe(f"{key}_{k}", f"{label} {k.capitalize().replace('Sodra', 'Södra')}", f"{label} {k.capitalize().replace('Sodra', 'Södra')} (legacy)", since, e,
               rf"{name} {k.capitalize().replace('Sodra', 'Södra')}$", parent=key) for k, e in groups.items()))),
)}

# The league whose SM final counts as a club's titles, whatever series the club plays in now (a legacy group counts as its parent).
# U19 Dam has none: its teams are juniors.
SM_OF_SWE = {"hockeyallsvenskan": "shl", "hockeyettan": "shl", "ndhl": "sdhl"}


def sm_league(league: str) -> str | None:
    if league in LEAGUES:
        return league
    lg = SWE_LEAGUES.get(league)
    return SM_OF_SWE.get(lg.parent or lg.key) if lg else None


@dataclass(frozen=True)
class Zone:
    """The places `first`..`last` of a regular-season table and what they go to: `final` (the playoffs or cup), `qualify` (a play-in or a
    qualifier) or `playout` (a play-out or a drop to a lower league)."""
    first: int
    last: int
    kind: str


@dataclass(frozen=True)
class ZoneRule:
    """The zones of a league from `since` (a season name, '2025/2026') until a later rule takes over."""
    since: str
    zones: tuple[Zone, ...]


# The zones of each league's regular-season table, from the national rulebook (Seriebestämmelser 2025/2026, pages 5-19). Groups are ranked
# on their own. Only the seasons the rulebook covers are marked: an earlier season's format is not known here.
# ponytail: Hockeyettan Norra has 19 clubs in 2026/2027 with its play-out between places 18 and 19 (a press notice, not the rulebook yet);
# add that rule when the 2026/27 rulebook can be read. Legacy groups and U19 Dam (a cup) have no zones.
ZONE_RULES: dict[str, tuple[ZoneRule, ...]] = {
    "shl": (ZoneRule("2025/2026", (Zone(1, 6, "final"), Zone(7, 10, "qualify"), Zone(13, 14, "playout"))),),
    "hockeyallsvenskan": (ZoneRule("2025/2026", (Zone(1, 6, "final"), Zone(7, 10, "qualify"), Zone(13, 14, "playout"))),),
    "sdhl": (ZoneRule("2025/2026", (Zone(1, 8, "final"), Zone(9, 10, "playout"))),),
    "hockeyettan": (ZoneRule("2025/2026", (Zone(1, 6, "final"), Zone(7, 10, "qualify"), Zone(19, 20, "playout"))),),
    "ndhl": (ZoneRule("2025/2026", (Zone(1, 4, "final"), Zone(5, 6, "playout"))),),
}


def zone_of(league: str, season: str, rank: int) -> str | None:
    """The zone a place of a league's season is in (its kind), or None when no rule covers the season or the place."""
    rules = [r for r in ZONE_RULES.get(league, ()) if r.since <= season]
    if not rules:
        return None
    return next((z.kind for z in max(rules, key=lambda r: r.since).zones if z.first <= rank <= z.last), None)


@dataclass(frozen=True)
class CupTie:
    """One tie of a series' playoff tree (Swehockey's overview): its round, name, the two sides (a team, or what the side waits for, 'Rk #7 in
    Hockeyettan Södra') and the series score once played ('2 - 1')."""
    round: str
    tie: str
    home: str
    away: str
    score: str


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
    team_uuid: str | None = None  # the id the games module uses for the club
    group: str = ""  # 'Norra'/'Södra' where a merged league's regular season has several series; '' otherwise

    @classmethod
    def from_api(cls, league: League, x: dict) -> Standing:
        info = x["info"]
        return cls(info["code"].strip(), league.club_id(info), x["Rank"], x["GP"], x["W"], x["OTW"], x["L"], x["OTL"],
                   x["G"], x["GA"], x["Points"], info["teamInfo"].get("teamMedia"), info["teamInfo"].get("teamUuid"))


def _team(x: dict) -> str:
    return (x["info"].get("team") or {}).get("code") or x["info"].get("teamCode") or "?"


def _born(info: dict) -> str | None:
    """The site's birthdate ('N/A' for old seasons)."""
    return info["birthDate"] if re.fullmatch(r"\d{4}-\d\d-\d\d", info.get("birthDate") or "") else None


def _team_uuid(x: dict) -> str | None:
    """The club's uuid, the id the standings and team pages use (SDHL's feed has it too)."""
    return (x["info"].get("team") or {}).get("uuid")


class _Stat:
    """Base of the row dataclasses stored per league and season: the column list and the INSERT come from the fields (a field
    with metadata skip=True is only passed around, not stored), so a new stat is one line. PREFIX names the key columns the
    caller supplies; game-log rows carry their own stage, so only league and season come from the caller."""
    TABLE: ClassVar[str]
    PREFIX: ClassVar[tuple[str, ...]] = ("league", "season", "stage")

    @classmethod
    def columns(cls) -> tuple[str, ...]:
        return tuple(f.name for f in fields(cls) if not f.metadata.get("skip"))  # type: ignore[arg-type]

    def values(self) -> tuple:
        return tuple(getattr(self, c) for c in self.columns())

    @classmethod
    def insert_sql(cls) -> str:
        cols = cls.PREFIX + cls.columns()
        return f"INSERT INTO {cls.TABLE} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) ON CONFLICT DO NOTHING"


@dataclass(frozen=True)
class Fixture:
    """A game of today or later: date, start time (HH:MM, local), clubs, arena, and where it stands: 'scheduled', 'live' (with the
    score so far) or 'final'. The clubs' uuids are only passed around; the importer resolves them to our team ids."""
    played_on: str
    starts: str | None
    home_name: str
    away_name: str
    venue: str | None = None
    home_goals: int | None = None
    away_goals: int | None = None
    state: str = "scheduled"
    decided_in: str | None = None      # 'ot' or 'so' once the game is over
    home_id: str | None = None
    away_id: str | None = None
    home_uuid: str | None = None
    away_uuid: str | None = None

    @property
    def start_minute(self) -> int | None:
        return int(self.starts[:2]) * 60 + int(self.starts[3:5]) if self.starts else None


def local_now() -> datetime:
    """Now in Sweden: the clock the leagues' start times and the banner's 'today' are read in."""
    return datetime.now(ZoneInfo("Europe/Stockholm"))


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
    team_uuid: str | None = None  # the club's uuid (team pages); NULL for Swehockey rows
    athlete_id: str | None = None  # the league site's numeric athlete id: the only id old seasons have; NULL for Swehockey rows
    born: str | None = None  # birthdate (YYYY-MM-DD): the site's, or the one Swehockey's roster gives; with the name it identifies a player

    @classmethod
    def from_api(cls, league: League, x: dict) -> Skater:
        i = x["info"]
        return cls(i["fullName"].strip(), _team(x), i.get("uuid"), x["GP"], x["TP"], x["G"], x["A"], x["PIM"], x["GWG"], x["PPG"], x["SOG"],
                   x["Hits"] if league.has_hits else None, x["BkS"] if league.has_hits else None,
                   x["Plus"], x["Minus"], x["PlusMinus"], mmss_to_seconds(x.get("TOI_GP")), team_uuid=_team_uuid(x), athlete_id=i.get("athleteId"), born=_born(i))

    @classmethod
    def from_swehockey(cls, x, team_code: str) -> Skater:
        """From a swehockey.SweSkater."""
        return cls(x.name, team_code, None, x.gp, x.tp, x.g, x.a, x.pim, x.gwg, x.ppg, x.sog, plus=x.plus, minus=x.minus, plus_minus=x.plus_minus, born=x.born)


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
    team_uuid: str | None = None
    athlete_id: str | None = None
    born: str | None = None

    @classmethod
    def from_api(cls, league: League, x: dict) -> Goalie:
        i = x["info"]
        return cls(i["fullName"].strip(), _team(x), i.get("uuid"), x["GP"], x["GPI"], x["SVS"], x["GA"], x["W"], x["T"], x["L"], x["SO"],
                   mmss_to_seconds(x["MIP"]), bool(x.get("ValidRanking")), team_uuid=_team_uuid(x), athlete_id=i.get("athleteId"), born=_born(i))

    @classmethod
    def from_swehockey(cls, x, team_code: str) -> Goalie:
        """From a swehockey.SweGoalie (it has no ties column)."""
        return cls(x.name, team_code, None, x.gp, x.gpi, x.svs, x.ga, x.w, None, x.l, x.so, x.mip, x.ranked, born=x.born)


def _int_value(x: dict | None) -> int | None:
    return x.get("value") if x else None


@dataclass(frozen=True)
class PlayerProfile:
    """A player's bio and portrait from the league site's profile page (one row per player and league)."""
    player_uuid: str
    full_name: str
    birth_date: str | None = None
    nationality: str | None = None
    position: str | None = None
    shoots: str | None = None
    height_cm: int | None = None
    weight_kg: int | None = None
    photo_url: str | None = None

    @staticmethod
    def _photo(media: dict | None, width: int = 320) -> str | None:
        """The portrait about `width` px wide (the site offers 160 to 1920): the narrowest one that is wide enough, else the widest."""
        if not media:
            return None
        sizes = sorted((int(w), url) for url, w in re.findall(r"(\S+)\s+(\d+)w", media.get("srcset") or ""))
        return next((u for w, u in sizes if w >= width), sizes[-1][1] if sizes else media.get("url") or None)

    @classmethod
    def from_api(cls, x: dict) -> PlayerProfile:
        return cls(x["uuid"], x["fullName"], x.get("birthDate"), x.get("nationality"), x.get("positionCode"), x.get("shoots"),
                   _int_value(x.get("height")), _int_value(x.get("weight")), cls._photo(x.get("media")))


@dataclass(frozen=True)
class GameRecord(_Stat):
    """One game of a season and stage. The league site names clubs by uuid (home_uuid/away_uuid, passed around only); the
    importer resolves them to our team ids (home_id/away_id)."""
    TABLE: ClassVar[str] = "game"
    game_uuid: str
    played_on: str
    home_id: str | None = None
    away_id: str | None = None
    home_name: str | None = None
    away_name: str | None = None
    home_goals: int | None = None
    away_goals: int | None = None
    decided_in: str | None = None      # 'ot' (overtime), 'so' (shootout), 'wo' (walkover) or None
    venue: str | None = None
    attendance: int | None = None
    home_uuid: str | None = field(default=None, metadata={"skip": True})
    away_uuid: str | None = field(default=None, metadata={"skip": True})

    @classmethod
    def from_site(cls, game: dict, row: dict) -> GameRecord:
        """From a games_games `games` entry and the `stats` row with the same game id (it has the local date, venue and attendance)."""
        score = row.get("GameScore") or {}
        return cls(game["uuid"], row["DateTime"][:10], None, None, game.get("homeTeamName"), game.get("awayTeamName"),
                   game.get("homeTeamResult"), game.get("awayTeamResult"), (score.get("decidedIn") or "").lower() or None,
                   row.get("Venue"), row.get("Attendance"), game.get("homeTeamUuid"), game.get("awayTeamUuid"))

    def is_home(self, team_id: str) -> bool:
        return team_id == self.home_id

    def opponent_of(self, team_id: str) -> str | None:
        return self.away_id if self.is_home(team_id) else self.home_id

    def result_for(self, team_id: str) -> str:
        """W/L/T, with the way an extra-time game was decided: OTW/OTL (overtime), SOW/SOL (penalty shots)."""
        gf, ga = (self.home_goals, self.away_goals) if self.is_home(team_id) else (self.away_goals, self.home_goals)
        if gf == ga:
            return "T"
        won = gf > ga
        extra = {"ot": "OT", "so": "SO"}.get(self.decided_in or "")
        return f"{extra}{'W' if won else 'L'}" if extra else "W" if won else "L"


def _series_label(row: dict) -> str:
    """The English name of a game-log row's series ('Regular season', 'Playoff')."""
    names = {s["language"]: s["translation"] for s in row.get("Series") or []}
    return names.get("en") or next(iter(names.values()), "")


@dataclass(frozen=True)
class _GameLog(_Stat):
    PREFIX: ClassVar[tuple[str, ...]] = ("league", "season")

    @staticmethod
    def _keys(player_uuid: str, row: dict) -> tuple:
        label = _series_label(row)
        return (player_uuid, row["Date"], row["HomeTeam"].strip(), row["GuestTeam"].strip(), "playoffs" if "playoff" in label.lower() else "regular", label)


@dataclass(frozen=True)
class SkaterGame(_GameLog):
    """One skater's line in one game (from the league site's player game log)."""
    TABLE: ClassVar[str] = "skater_game"
    player_uuid: str
    played_on: str
    home_team: str
    away_team: str
    stage: str
    series: str
    g: int | None = None
    a: int | None = None
    tp: int | None = None
    plus_minus: int | None = None
    pim: int | None = None
    ppg: int | None = None
    shg: int | None = None
    gwg: int | None = None
    sog: int | None = None
    hits: int | None = None
    toi_seconds: int | None = None

    @classmethod
    def from_log(cls, player_uuid: str, row: dict) -> SkaterGame:
        return cls(*cls._keys(player_uuid, row), row["G"], row["A"], row["TP"], row["PlusMinus"], row["PIM"], row["PPG"], row["SHG"], row["GWG"],
                   row["SOG"], row["HITS"], mmss_to_seconds(row.get("TOI")))


@dataclass(frozen=True)
class GoalieGame(_GameLog):
    """One goalie's line in one game."""
    TABLE: ClassVar[str] = "goalie_game"
    player_uuid: str
    played_on: str
    home_team: str
    away_team: str
    stage: str
    series: str
    gpi: int | None = None
    gs: int | None = None
    w: int | None = None
    t: int | None = None
    l: int | None = None
    so: int | None = None
    ga: int | None = None
    soga: int | None = None   # shots on goal against
    svs: int | None = None
    gaa: int | None = None       # hundredths, see hundredths()
    svs_pct: int | None = None   # hundredths

    @classmethod
    def from_log(cls, player_uuid: str, row: dict) -> GoalieGame:
        return cls(*cls._keys(player_uuid, row), row["GPI"], row["GS"], row["W"], row["T"], row["L"], row["SO"], row["GA"], row["SOGA"], row["SVS"],
                   hundredths(row.get("GAA")), hundredths(row.get("SVSPerc")))


TEAM_COLUMNS = {"G": "gf", "SOG": "sog", "SEff": "se_pct", "SVS": "svs", "SOGA": "soga", "SVSPerc": "svs_pct", "PPG": "ppg", "PPOpp": "ppopp",
                "PPPerc": "pp_pct", "FOW": "fow", "FO": "fo", "FOPerc": "fo_pct", "PPGA": "ppga", "PKOpp": "pkopp", "PKPerc": "pk_pct",
                "GPG": "gpg", "GAPG": "gapg"}  # column of the site's team tables -> TeamSeason field
TEAM_RATES = {"SEff", "SVSPerc", "PPPerc", "FOPerc", "PKPerc", "GPG", "GAPG"}  # percentages and per-game rates (sent as strings)


def hundredths(v: str | float | None) -> int | None:
    """A rate (a percentage, an average) as a whole number of hundredths, so it is stored as INT64: 91.53 -> 9153. None stays None."""
    return None if v in (None, "") else round(float(v) * 100)


@dataclass(frozen=True)
class TeamSeason(_Stat):
    """One club's team totals for one season: goals, shots, saves, power play, penalty kill, faceoffs and per-game figures, from the
    league site's team tables (LeagueSite.team_seasons merges them by club). Closed seasons are stored once."""
    TABLE: ClassVar[str] = "team_stat"
    PREFIX: ClassVar[tuple[str, ...]] = ("league",)
    season: str
    team_uuid: str
    gf: int | None = None
    sog: int | None = None
    se_pct: int | None = None  # hundredths for rates
    svs: int | None = None
    soga: int | None = None
    svs_pct: int | None = None  # hundredths for rates
    ppg: int | None = None
    ppopp: int | None = None
    pp_pct: int | None = None  # hundredths for rates
    fow: int | None = None
    fo: int | None = None
    fo_pct: int | None = None  # hundredths for rates
    ppga: int | None = None
    pkopp: int | None = None
    pk_pct: int | None = None  # hundredths for rates
    gpg: int | None = None  # hundredths for rates
    gapg: int | None = None  # hundredths for rates

    @classmethod
    def from_row(cls, season: str, team_uuid: str, row: dict) -> TeamSeason:
        """`row` is the club's columns of all team tables of the season, merged."""
        return cls(season, team_uuid, **{f: (hundredths if c in TEAM_RATES else int)(row[c]) for c, f in TEAM_COLUMNS.items() if row.get(c) is not None})


@dataclass(frozen=True)
class ClubInfo(_Stat):
    """A club's own information from the league site's club page (what its "Till lagsidan" page shows): founding year, titles,
    address, contacts and staff. The press contact is not stored."""
    TABLE: ClassVar[str] = "team_info"
    PREFIX: ClassVar[tuple[str, ...]] = ("league",)
    team_uuid: str
    owner_instance_id: str | None
    founded: str | None
    titles: str | None      # SM gold, e.g. "3 st (1978, 2013, 2014)"
    finals: str | None
    address: str | None
    phone: str | None
    email: str | None
    chairman: str | None
    manager: str | None
    website: str | None
    arena: str | None

    @classmethod
    def from_api(cls, league: League, x: dict) -> ClubInfo:
        info = x.get("info") or {}
        return cls(x["uuid"], x.get("ownerInstanceId") or None, info.get("founded") or None, info.get("golds") or None,
                   info.get("finals") or None, info.get("address") or None, info.get("phone") or None, info.get("email") or None,
                   info.get("chairman") or None, info.get("manager") or None, x.get("publicUrl") or None, x.get("arenaName") or None)
