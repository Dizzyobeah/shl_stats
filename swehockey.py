"""stats.swehockey.se (the Swedish Ice Hockey Association's statistics): plain HTML pages, no API.
The importer uses it only to fill what shl.se/sdhl.se lack (see CLAUDE.md). `Swehockey` does the fetching; the parsers are pure
functions over page text; `GoalieMatcher` and `TeamCodes` join its rows to the league sites'."""
import html
import re
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Callable

import requests

from models import REGIONS, CupTie, DistrictClub, Fixture, Game, GameRecord, Standing, SweLeague, extra_series, pick_series
from playoff import Playoff

BASE = "https://stats.swehockey.se"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; hockey-stats/0.1)"}
# Any old series page of a league works as the entry point: its season menu lists every season of that league.
ENTRY = {"shl": 18263, "sdhl": 18267}
REGULAR = re.compile(r"(SHL|Elitserien|SDHL|Riksserien)\b")  # 'Riksserien Damer' was SDHL's name until 2016
PLAYOFF = re.compile(r"SM[- ]slutspel\b")  # 2020/21 writes it without the hyphen
SKATER = ("rk", "no", "name", "pos", "gp", "g", "a", "tp", "pim", "plus", "minus", "plus_minus", "gwg", "ppg", "shg", "sog", "sg_pct",
          "fo_won", "fo_lost", "fo", "fo_pct")
GOALIE = ("rk", "no", "name", "gpt", "gp", "gpi", "mip", "ga", "svs", "sog", "svs_pct", "gaa", "so", "w", "l")
# Seasons up to 2008/09 (HockeyAllsvenskan 2005/06-2007/08) add games-tied-goals (GTG) for skaters and ties (T) for goalies.
SKATER_OLD = SKATER[:13] + ("gtg",) + SKATER[13:]
GOALIE_OLD = GOALIE[:14] + ("t",) + GOALIE[14:]
# The women's second tier (NDHL / Dam HockeyAllsvenskan) lists no +/-, shots or faceoffs.
SKATER_SHORT = ("rk", "no", "name", "pos", "gp", "g", "a", "tp", "pim", "gwg", "ppg", "shg")
LAYOUTS = (SKATER, SKATER_OLD, SKATER_SHORT, GOALIE, GOALIE_OLD)


@dataclass(frozen=True)
class SweSkater:
    """A skater row of a 'Players By Team' page (only the columns the app stores)."""
    team: str
    name: str
    gp: int | None = None
    tp: int | None = None
    g: int | None = None
    a: int | None = None
    pim: int | None = None
    gwg: int | None = None
    ppg: int | None = None
    sog: int | None = None
    plus: int | None = None
    minus: int | None = None
    plus_minus: int | None = None
    no: int | None = field(default=None, compare=False)  # shirt number, to tell namesakes apart in the roster
    born: str | None = None


@dataclass(frozen=True)
class SweGoalie:
    """A goalie row. gpi = games played in, mip = minutes played in seconds, ranked = over 40% of the team's time."""
    team: str
    name: str
    gp: int | None = None
    gpi: int | None = None
    svs: int | None = None
    ga: int | None = None
    w: int | None = None
    l: int | None = None
    so: int | None = None
    mip: int | None = None
    ranked: bool = False
    no: int | None = field(default=None, compare=False)
    born: str | None = None


def _only(cls, x: dict) -> dict:
    return {k: v for k, v in x.items() if k in cls.__dataclass_fields__}


class Swehockey:
    """The site's pages, fetched politely (a pause before every request: a few dozen pages per run)."""

    def __init__(self, delay: float = 1.0) -> None:
        self.delay = delay

    def get(self, path: str) -> str:
        time.sleep(self.delay)
        r = requests.get(BASE + path, headers=HEADERS, timeout=90)
        r.raise_for_status()
        return r.text

    def seasons(self, league: str, skip: set[str] = frozenset()) -> dict[str, dict]:
        """{'2011/2012': {'regular': id, 'playoff': id}} for every season of a league. Each season page is fetched to read its
        series menu (the season menu may link any of its series); seasons in `skip` are not fetched."""
        return self._seasons(f"/ScheduleAndResults/Overview/{ENTRY[league]}", series_ids, skip)

    def league_seasons(self, league: SweLeague, skip: set[str] = frozenset()) -> dict[str, dict]:
        """The same for a Swehockey-only league, keeping only the seasons that have a regular-season series by its name rule.
        ponytail: leagues that share a competition (the two groups) each read its season pages again."""
        first = int(league.since[:4])  # seasons by their first year
        both = lambda v: "regular" not in league.extra_kinds or extra_series(v["series"], ("regular",), {v["regular"]})  # a merged league needs every group
        keep = lambda v: v["regular"] and both(v) or league.playoff_seasons and v["playoff"]
        return {k: v for k, v in self._seasons(league.entry, league.series, skip).items() if keep(v) and int(k[:4]) >= first}

    def _seasons(self, entry: str, pick, skip: set[str]) -> dict[str, dict]:
        out = {}
        for path, label in _selects(self.get(entry))[0]:
            if not re.fullmatch(r"\d{4}-\d{2}", label) or season_name(label) in skip:
                continue  # 'Cups' and seasons already known
            page = self.get(path)
            menu = _selects(page)
            ids = pick(menu[1] if len(menu) > 1 else [])
            if ids == {"regular": None, "playoff": None}:  # a season with one series has no series menu (SHL 2019/20: playoffs cancelled)
                ids = pick([(path, _text((re.search(r"<h1>(.*?)</h1>", page, re.S) or [None, ""])[1]))])
            out[season_name(label)] = ids
        return out

    def standings(self, series: int) -> list[Standing]:
        return standings(self.get(f"/ScheduleAndResults/Standings/{series}"))

    def cup(self, series: int) -> list[CupTie]:
        return cup_ties(self.get(f"/ScheduleAndResults/Overview/{series}"))

    def final(self, series: int) -> tuple[str, str] | None:
        return final(self.get(f"/ScheduleAndResults/Overview/{series}"))

    def players(self, series: int) -> tuple[list[SweSkater], list[SweGoalie]]:
        """The series' players with their birthdates (from its roster page, the only id a player has here). A roster that cannot
        be read leaves the birthdates empty: the stats are still worth having."""
        skaters, goalies = players_by_team(self.get(f"/Teams/Info/PlayersByTeam/{series}"))
        try:
            entries = roster(self.get(f"/Teams/Info/TeamRoster/{series}"))
        except requests.RequestException:
            entries = []
        return attach_born(skaters, entries), attach_born(goalies, entries)

    def schedule(self, series: int) -> list[GameRecord]:
        return schedule(self.get(f"/ScheduleAndResults/Schedule/{series}"))

    def fixtures(self, series: int) -> list[Fixture]:
        return fixtures(self.get(f"/ScheduleAndResults/Schedule/{series}"))

    def clubs(self) -> list[DistrictClub]:
        """Every club of the 22 district pages, tagged with its region and landskap."""
        return [DistrictClub(name, logo, landskap, region) for region, districts in REGIONS.items() for landskap, slug in districts.items()
                for name, logo in district_clubs(self.get(f"/District/{slug}"))]


def district_clubs(page: str) -> list[tuple[str, str]]:
    """[(name, logo url)] of a district page: one figure per club, the logo image followed by the name caption."""
    return [(_text(name), logo) for logo, name in re.findall(r'<img[^>]*src="([^"]+)"[^>]*/>\s*<figcaption[^>]*>(.*?)</figcaption>', page, re.S)]


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _rows(page: str) -> list[list[str]]:
    return [[_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)] for r in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S)]


def _selects(page: str) -> list[list[tuple[str, str]]]:
    return [[(v, _text(t)) for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m, re.S)]
            for m in re.findall(r"<select[^>]*>(.*?)</select>", page, re.S)]


def _int(v: str) -> int | None:
    return int(v) if re.fullmatch(r"-?\d+", v or "") else None


def mip_seconds(v: str) -> int | None:
    """'1331:28' -> 79888 (minutes:seconds played)."""
    m = re.fullmatch(r"(\d+):(\d\d)", v or "")
    return int(m[1]) * 60 + int(m[2]) if m else None


def flip_name(v: str) -> str:
    """'Holopainen, Elisa' -> 'Elisa Holopainen', the order shl.se/sdhl.se use, so the two sources' names can be joined.
    The '**' Swehockey puts after the first name of a player who changed teams is dropped."""
    last, _, first = v.replace("*", "").partition(",")
    return f"{first.strip()} {last.strip()}".strip() if first else v.strip()


def name_key(name: str) -> str:
    """A name for comparing across sources: no accents, case or punctuation ('Viktorie Švejdová' == 'Viktorie Svejdova')."""
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


class TeamCodes:
    """{Swehockey team name: the league site's team code}. Learned per season from the players both sources list, and kept
    across seasons so an old season's clubs reuse what newer ones taught."""

    def __init__(self, known: dict[str, str] | None = None) -> None:
        self.known = dict(known or {})

    def learn(self, players: list, site_rows: list[dict]) -> None:
        """Vote by the players listed in both (a site name with more than one code that season, a traded player, does not vote)."""
        codes: dict[str, set] = {}
        for r in site_rows:
            codes.setdefault(r["player_name"], set()).add(r["team_code"])
        votes: dict[str, Counter] = {}
        for p in players:
            c = codes.get(p.name)
            if c and len(c) == 1:
                votes.setdefault(p.team, Counter())[next(iter(c))] += 1
        self.known |= {team: c.most_common(1)[0][0] for team, c in votes.items()}

    def __call__(self, team: str) -> str:
        return self.known.get(team, team)  # ponytail: a club no site row ever matched keeps Swehockey's full name as its code


class GoalieMatcher:
    """Pairs the league site's goalie rows with Swehockey's goalies (ranked flag set) to take their minutes and ranking."""

    def __init__(self, goalies: list[SweGoalie], code: Callable[[str], str]) -> None:
        self.goalies, self.code = goalies, code
        self.by_name: dict[str, list[SweGoalie]] = {}
        for g in goalies:
            self.by_name.setdefault(name_key(g.name), []).append(g)

    def match(self, site: list[dict]) -> dict:
        """{site row id: (minutes, ranked flag)} for site rows (id, player_name, team_code, gpi). By name ignoring accents, on the
        same team if the name has several rows; a site row covering two teams (one row for a traded goalie) gets the sum of her
        rows. Without a name match (married names such as Mäkinen -> Suonpää, site typos), the one goalie of that team with the
        same games-in-game count."""
        site_names = {name_key(x["player_name"]) for x in site}
        out, used = {}, set()
        for r in site:
            cands = self.by_name.get(name_key(r["player_name"]), [])
            same_team = [g for g in cands if self.code(g.team) == r["team_code"]]
            if len(same_team) == 1 and same_team[0].gpi == r["gpi"]:
                picked = same_team
            elif cands and sum(g.gpi or 0 for g in cands) == r["gpi"]:
                picked = cands  # the site's one row covers all her teams that season
            else:
                picked = same_team if len(same_team) == 1 else cands if len(cands) == 1 else []
            if not picked:
                picked = [g for g in self.goalies if self.code(g.team) == r["team_code"] and g.gpi == r["gpi"] and id(g) not in used
                          and name_key(g.name) not in site_names]
                if len(picked) != 1:
                    continue
            used.update(id(g) for g in picked)
            out[r["id"]] = (sum(g.mip or 0 for g in picked) or None, any(g.ranked for g in picked))
        return out


def season_name(label: str) -> str:
    """'2011-12' -> '2011/2012'."""
    y = int(label[:4])
    return f"{y}/{y + 1}"


def series_ids(options: list[tuple[str, str]]) -> dict[str, int | None]:
    """The regular-season and playoff series among one season's series menu."""
    return pick_series(options, REGULAR, PLAYOFF)


def players_by_team(page: str) -> tuple[list[SweSkater], list[SweGoalie]]:
    """Skaters and goalies from a 'Players By Team' page: one section per team, each opened by <a id="Team name">."""
    skaters, goalies = [], []
    for team, section in re.findall(r'<a id="([^"]+)">\s*</a>(.*?)(?=<a id="|\Z)', page, re.S):
        team = html.unescape(team).strip()
        for r in _rows(section):
            if not r or not r[0].isdigit():
                continue
            cols = next((c for c in LAYOUTS if len(c) == len(r)), None)
            if cols is None:
                continue
            x = dict(zip(cols, r))
            row = {k: _int(v) for k, v in x.items() if k not in ("name", "pos", "mip")}
            if "gpi" in cols:
                goalies.append(SweGoalie(team, flip_name(x["name"]), **_only(SweGoalie, row), mip=mip_seconds(x["mip"])))
            else:
                skaters.append(SweSkater(team, flip_name(x["name"]), **_only(SweSkater, row)))
    return skaters, goalies


@dataclass(frozen=True)
class RosterEntry:
    name: str
    born: str
    no: int | None


def roster(page: str) -> list[RosterEntry]:
    """Name, birthdate and shirt number of every player of a 'Team Roster' page (columns found by their header names)."""
    out, cols = [], None
    for r in _rows(page):
        if "Name" in r and "Birthdate" in r:
            cols = (r.index("No") if "No" in r else 0, r.index("Name"), r.index("Birthdate"))
        elif cols and len(r) > max(cols) and re.fullmatch(r"\d{4}-\d\d-\d\d", r[cols[2]]):
            out.append(RosterEntry(flip_name(r[cols[1]]), r[cols[2]], _int(r[cols[0]])))
    return out


def attach_born(rows: list, entries: list[RosterEntry]) -> list:
    """Each skater or goalie with the birthdate of the roster entry of that name (accents and case ignored). A name with two
    birthdates (namesakes in one series) is narrowed by shirt number; if that does not settle it the birthdate stays empty."""
    by_name: dict[str, list[RosterEntry]] = {}
    for e in entries:
        by_name.setdefault(name_key(e.name), []).append(e)
    out = []
    for r in rows:
        cands = by_name.get(name_key(r.name), [])
        born = {e.born for e in cands}
        if len(born) > 1:
            born = {e.born for e in cands if e.no == r.no}
        out.append(replace(r, born=born.pop()) if len(born) == 1 else r)
    return out


def mark_ranked(goalies: list[SweGoalie]) -> list[SweGoalie]:
    """The goalies with `ranked` set for those Swehockey ranks: more than 40% of their team's total game time (its stated rule).
    ponytail: team time = the sum of its goalies' minutes, so empty-net time is not counted; close enough for a 40% cut."""
    total: dict[str, int] = {}
    for g in goalies:
        total[g.team] = total.get(g.team, 0) + (g.mip or 0)
    return [replace(g, ranked=bool(g.mip and g.mip > 0.4 * total[g.team])) for g in goalies]


def standings(page: str) -> list[Standing]:
    """Rows of a 'Standings' page (team_id left empty: the importer matches clubs), columns read by their header names
    (RK Team GP W T L GF:GA GD TP OTW OTL GWSW GWSL)."""
    out, head = [], None
    for r in _rows(page):
        if not r or not r[0]:
            continue  # spacer rows between groups of the table
        if r[0] == "RK" and not out:
            head = r
        elif head and r[0].isdigit() and len(r) == len(head):
            x = dict(zip(head, r))
            m = re.match(r"(\d+):(\d+)", x.get("GF:GA (GD)", ""))
            n = lambda k: _int(x.get(k, "")) or 0
            # W/L are regulation results; T counts games decided in overtime or shootout (OTW/OTL/GWSW/GWSL).
            out.append(Standing(x["Team"], "", int(x["RK"]), _int(x["GP"]), _int(x["W"]), n("OTW") + n("GWSW"), _int(x["L"]), n("OTL") + n("GWSL"),
                                int(m[1]) if m else None, int(m[2]) if m else None, _int(x["TP"])))
        elif out:
            break  # the 'Home' and 'Away' tables follow the total
    return out


def games(page: str) -> list[Game]:
    """Played games on a playoff Overview page: '|2026-03-17|Behrn Arena|Örebro HK - Luleå HF|2 - 6|' (venue may be missing).
    Only for pages without series rows; see `final` for why."""
    text = re.sub(r"\s+", " ", "|".join(_text(c) for c in re.split(r"<[^>]+>", page) if c.strip()))
    return [Game(d, h.strip(), a.strip(), int(x), int(y))
            for d, h, a, x, y in re.findall(r"(?:^|\|)(\d{4}-\d\d-\d\d)\|(?:[^|]*\|)?([^|]+?) - ([^|]+?)\|(\d+) - (\d+)(?=\||$)", text)]


def schedule(page: str) -> list[GameRecord]:
    """The played games of a series' 'Schedule' page: one table row per game with date (and time; a day's later games may leave the date out), 'Home - Away' (playoff rows add
    the round after a line break), the result linked to /Game/Events/<id>, period scores, attendance and venue. The clubs are left
    unresolved (home_id/away_id None). Hockeyettan's table covers both groups and ends with a 'Group' column, which is not the venue."""
    out, grouped, day = [], bool(re.search(r"<th[^>]*>\s*Group\s*</th>", page)), None
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        game_id = re.search(r"/Game/Events/(\d+)", tr)
        raw = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        cells = [_text(c) for c in raw]
        date = next((m[1] for c in cells if (m := re.match(r"(\d{4}-\d\d-\d\d)( \d\d:\d\d)?$", c))), None)
        day = date = date or day  # the date is only printed on a day's first row (HockeyAllsvenskan 2018/19-): later games that day show just the time
        score = next((m for c in cells if (m := re.fullmatch(r"(\d+) - (\d+)", c))), None)
        i = next((i for i, c in enumerate(raw) if re.search(r"\S - \S", _text(re.split(r"<br", c)[0])) and not re.fullmatch(r"\d+ - \d+", cells[i])), None)
        if not (game_id and score and date and i is not None):
            continue  # a game not played yet has no result link
        home, _, away = _text(re.split(r"<br", raw[i])[0]).partition(" - ")
        tail = cells[i + 2:][:-1 if grouped else None]  # period scores, attendance, venue
        out.append(GameRecord(f"swe:{game_id[1]}", date, home_name=home.strip(), away_name=away.strip(), home_goals=int(score[1]),
                              away_goals=int(score[2]), venue=(tail[-1] or None) if tail else None, attendance=next((int(c) for c in tail if c.isdigit()), None)))
    return out


def fixtures(page: str) -> list[Fixture]:
    """Every game row of a series' 'Schedule' page with a start time: not played yet ('scheduled'), or with a result ('live'; the page
    does not say when a game is over, so the importer decides). Like `schedule`: the date may share the time's cell, a day's later rows
    may omit it, and the arena is the last cell (Hockeyettan's trailing 'Group' cell is dropped). Times are Swedish time already; 00:00 is a
    time not set yet, so `starts` is None."""
    out, grouped, day = [], bool(re.search(r"<th[^>]*>\s*Group\s*</th>", page)), None
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        cells = cells[:-1] if grouped else cells
        parts = [m for c in cells if (m := re.fullmatch(r"(?:(\d{4}-\d\d-\d\d) ?)?(\d\d:\d\d)?", c)) and (m[1] or m[2])]
        date, clock = next((m[1] for m in parts if m[1]), None), next((m[2] for m in parts if m[2]), None)
        score = next((m for c in cells if (m := re.fullmatch(r"(\d+) - (\d+)", c))), None)
        teams = next((c for c in cells if " - " in c and not re.fullmatch(r"\d+ - \d+", c)), None)
        day = date or day
        if clock and day and teams:
            home, _, away = teams.partition(" - ")
            # 00:00 is a time not set yet (a playoff game to come)
            out.append(Fixture(day, None if clock == "00:00" else clock, home.strip(), away.strip(), cells[-1] or None, *((int(score[1]), int(score[2]), "live") if score and "/Game/Events/" in tr else (None, None, "scheduled"))))
    return out


def cup_ties(page: str) -> list[CupTie]:
    """The playoff tree of a series' overview page, read from its 'Schedule and Results' part: each tie under its round's heading, earliest round
    first, with 'home - away' (a team, or what it waits for) and the series score ('' until played). A series with a table has no ties."""
    out, rnd = [], ""
    tie = (r'<td class="tdHeader\s*"[^>]*>\s*<b>(.*?)</b></td>\s*<td class="tdHeader"[^>]*>(?:<i\s*/>|<i>.*?</i>)</td></tr>\s*'
           r'<tr><td class="td\w+ cupGameTeams"[^>]*>(.*?)</td>\s*<td[^>]*><b>(.*?)</b></td>')
    for m in re.finditer(rf'<td[^>]*class="tdSubTitle"[^>]*>(.*?)</td>|{tie}', page.partition("<h2>Schedule and Results</h2>")[2], re.S):
        if m[1] is not None:
            rnd = _text(m[1])
        else:
            home, _, away = _text(m[3]).partition(" - ")
            out.append(CupTie(rnd, _text(m[2]), home, away, _text(m[4])))
    return out


def final(page: str) -> tuple[str, str] | None:
    """(winner, loser) of the final on a playoff series' Overview page: the series row (class cupGameTeams) under the 'Final'
    heading of its schedule, whose score counts series wins ('Skellefteå AIK - Rögle BK' 4 - 1). None if there is none or it
    is level. The game list below each series is not used: on old pages it repeats the series' team order for every game
    while the score follows the real home team (SHL 2011/12), so per-game winners come out wrong."""
    heads = [(m.start(), _text(m[1])) for m in re.finditer(r'class="tdHeader[^"]*"[^>]*>\s*<b>(.*?)</b>', page, re.S)]
    found, rows = None, 0
    for m in re.finditer(r"cupGameTeams[^>]*>(.*?)</td>\s*<td[^>]*>\s*<b>\s*(\d+)\s*-\s*(\d+)\s*</b>", page, re.S):
        rows += 1
        head = max((h for h in heads if h[0] < m.start()), default=(0, ""))[1]
        if re.fullmatch(r"Final\b.*", head) and not head.startswith("Finals"):
            found = (_text(m[1]), int(m[2]), int(m[3]))
    if not found:  # old SHL pages (2002/03-2006/07) have no series rows, only games: fall back to them
        return None if rows else Playoff(games(page)).final()
    a, _, b = found[0].partition(" - ")
    return (a.strip(), b.strip()) if found[1] > found[2] else (b.strip(), a.strip()) if found[2] > found[1] else None
