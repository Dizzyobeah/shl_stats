"""Pure logic over database rows: the seasons race, title tallies, team matching and career totals. No I/O."""
from __future__ import annotations

import colorsys
import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import quote
import unicodedata


@dataclass
class TeamRace:
    name: str
    counts: list[int] = field(default_factory=list)  # cumulative seasons after each season


@dataclass
class Race:
    seasons: list[str]
    teams: dict[str, TeamRace]

    @classmethod
    def from_rows(cls, rows: list[dict]) -> Race:
        """From db season_rows. Keyed on teamId (stable across renames, unlike the display name; 'Örebro' is two different clubs).
        A team keeps its total through relegation; the latest name wins."""
        by_season: dict[str, dict[str, str]] = {}
        for r in rows:
            by_season.setdefault(r["season"], {})[r["team_id"]] = r["team_name"].strip()
        teams: dict[str, TeamRace] = {}
        total: dict[str, int] = {}
        for names in by_season.values():
            for t, n in names.items():
                total[t] = total.get(t, 0) + 1
                teams.setdefault(t, TeamRace(n)).name = n
            for t, v in teams.items():
                v.counts.append(total.get(t, 0))
        for v in teams.values():  # teams that appear later: pad the front with zeros
            v.counts = [0] * (len(by_season) - len(v.counts)) + v.counts
        return cls(list(by_season), teams)

    def to_dict(self, assets: dict[str, TeamAsset]) -> dict:
        """The JSON the chart reads; each team carries its colour and logo when it has them."""
        teams = {}
        for tid, t in self.teams.items():
            a = assets.get(tid) or TeamAsset.fallback(tid)
            teams[tid] = {"name": t.name, "counts": t.counts, "colour": a.colour, "logo": a.logo}
        return {"seasons": self.seasons, "teams": teams}


@dataclass
class Title:
    team_id: str
    name: str
    seasons: list[str] = field(default_factory=list)

    @property
    def titles(self) -> int:
        return len(self.seasons)

    @classmethod
    def board(cls, rows: list[dict]) -> list[Title]:
        """Teams ranked 1 when a season ended, most titles first. Seasons still in progress have no champion yet and are skipped."""
        out: dict[str, Title] = {}
        for r in rows:
            if r["rank"] == 1 and r["state"] != "active":
                t = out.setdefault(r["team_id"], cls(r["team_id"], ""))
                t.name = r["team_name"].strip()
                t.seasons.append(r["season"])
        return sorted(out.values(), key=lambda t: (-t.titles, t.seasons[0]))


def fallback_colour(team_id: str) -> str:
    """A club with no colour of its own (no logo, or a logo with no strong colour) still gets a bar colour that is its own: a steady
    hue from its id (md5, since hash() changes per process), never the same grey for every such club."""
    hue = int(hashlib.md5(team_id.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    r, g, b = colorsys.hls_to_rgb(hue, 0.4, 0.6)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


@dataclass(frozen=True)
class TeamAsset:
    colour: str
    logo: str | None  # the team's logo route (/logo/<team id>, served from the database), None if it has none

    @classmethod
    def fallback(cls, team_id: str) -> TeamAsset:
        return cls(fallback_colour(team_id), None)

    @classmethod
    def from_row(cls, row: dict) -> TeamAsset:
        return cls(row["colour"], f"/logo/{quote(row['team_id'], safe='')}" if row["has_logo"] else None)


# The frontend's routes (web/src/app/[league]/...). A season's name has a slash, so its route uses a dash: 2025/2026 -> 2025-2026.
def player_link(league: str, uuid: str) -> str:
    return f"/{league}/player/{quote(uuid, safe='')}"


def team_link(league: str, team_id: str, season: str | None = None) -> str:
    """A club's page; with a season, the page opens that season's players first."""
    return f"/{league}/team/{quote(team_id, safe='')}" + (f"?season={quote(season, safe='')}" if season else "")


def season_link(league: str, name: str) -> str:
    return f"/{league}/season/{name.replace('/', '-')}"


@dataclass(frozen=True)
class Honours:
    """A club's SM final seasons: the ones it won and every one it played (won or lost), newest first. Our own results, not the
    league site's free-form club text."""
    golds: tuple[str, ...] = ()
    finals: tuple[str, ...] = ()

    @classmethod
    def from_finals(cls, rows: list[dict], team_id: str) -> Honours:
        """`rows` are seasons with champion_id/finalist_id (a season with no final has no champion)."""
        golds = tuple(r["name"] for r in rows if r["champion_id"] == team_id)
        finals = tuple(r["name"] for r in rows if team_id in (r["champion_id"], r["finalist_id"]))
        return cls(golds, finals)

    @staticmethod
    def _line(seasons: tuple[str, ...]) -> str | None:
        """'4 st (2015, 2018, 2021, 2023)': the years the seasons ended; None for none."""
        years = sorted(s.split("/")[-1] for s in seasons)
        return f"{len(years)} st ({', '.join(years)})" if years else None

    def gold_line(self) -> str | None:
        return self._line(self.golds)

    def final_line(self) -> str | None:
        return self._line(self.finals)


class TeamMatcher:
    """Finds the club a name from another source refers to, among {key: name} candidates."""

    def __init__(self, candidates: dict[str, str]) -> None:
        self.candidates = candidates

    @staticmethod
    def _norm(name: str) -> str:
        return re.sub(r"[\s.\-/]", "", name.casefold())

    def match(self, name: str) -> str | None:
        """The candidate's name (or its part before '/') must be contained in the name, ignoring case and spaces; the longest
        match wins. 'Linköpings HC' -> 'Linköping', 'Luleå HF' -> 'Luleå/MSSK', 'HV 71' -> 'HV71', 'Skellefteå AIK' -> 'Skellefteå' not 'AIK'."""
        n, best, length = self._norm(name), None, 0
        for key, cand in self.candidates.items():
            for part in {self._norm(cand), self._norm(cand.split("/")[0])}:
                if part and part in n and len(part) > length:
                    best, length = key, len(part)
        return best

    def without(self, used: set[str]) -> TeamMatcher:
        return TeamMatcher({k: v for k, v in self.candidates.items() if k not in used})


@dataclass
class SkaterCareer:
    name: str
    teams: list[str]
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
    toi: int | None = None   # average seconds per game
    tppg: int = 0            # points per game, in hundredths
    rank: int | None = None
    uuid: str | None = None   # the player's id, if the rows had one (the profile page is keyed by it)
    clubs: list = field(default_factory=list)   # (team code, club key, latest season) per club, for the links to the club pages


@dataclass
class GoalieCareer:
    name: str
    teams: list[str]
    gp: int | None = None
    gpi: int | None = None
    svs: int | None = None
    ga: int | None = None
    w: int | None = None
    t: int | None = None
    l: int | None = None
    so: int | None = None
    mip_seconds: int | None = None
    svs_pct: int | None = None   # hundredths of a percent, e.g. 9153 = 91.53%
    gaa: int | None = None       # goals against per 60 minutes, in hundredths
    qualified: bool = False
    rank: int | None = None
    uuid: str | None = None
    clubs: list = field(default_factory=list)


def _norm(name: str) -> str:
    """A name without accents or case, to join the same player across sources."""
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()


class CareerBook:
    """Career totals per player over all seasons of a list of db stat rows. Subclasses say which stats to sum."""
    CAREER: type
    SUMMED: tuple[str, ...]

    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self._athletes = {r["athlete_id"]: r["player_uuid"] for r in rows if r.get("athlete_id") and r["player_uuid"]}  # athlete id -> uuid
        self._born_keys = {(_norm(r["player_name"]), r["born"]): self._own(r) for r in rows if r.get("born") and self._own(r)}
        self._idless: dict[int, str] = {}  # id(row) -> key, for rows without a player id
        self._assign_idless()

    def _own(self, r: dict) -> str | None:
        """The row's own id: the player uuid, else its athlete id (as the athlete's uuid where another season has one)."""
        a = r.get("athlete_id")
        return r["player_uuid"] or (self._athletes.get(a) or f"ath:{a}" if a else None)

    def _known(self, r: dict) -> str | None:
        """The row's identity where it has one: its own id, else its name and birthdate (the key of the same man in a row that has an id,
        or `born:` + name + birthdate), which holds across clubs and tells two same-name players of one club apart."""
        if (k := self._own(r)):
            return k
        b = r.get("born")
        return self._born_keys.get((_norm(r["player_name"]), b), f"born:{r['player_name']}|{b}") if b else None

    def _assign_idless(self) -> None:
        """Seasons before ~2000 carry no player uuid but the league site gives every athlete a numeric id (`athlete_id`), which
        keys the row. Only a row with neither (Swehockey's) is placed by this guess, since the same name is often several people. A row with no id
        joins the person of that name who played for the same club within five seasons (an id'd player or an
        earlier id-less chain); else, the only person of that name in the league with no row that season and none 20 years away, else the one with a row within two seasons but none that season (a move); else it
        starts a new person. Never by name alone.
        ponytail: a player who moves clubs while a namesake is also active may split in two; there is no id to tell."""
        year = lambda r: int(r["season"][:4])
        people: dict[str, list[tuple[int, str]]] = {}   # key -> (start year, club) of its rows
        by_name: dict[str, list[str]] = {}
        for r in self.rows:
            if (k := self._known(r)):
                people.setdefault(k, []).append((year(r), r["team_code"]))
                if k not in by_name.setdefault(r["player_name"], []):
                    by_name[r["player_name"]].append(k)
        for r in sorted((r for r in self.rows if not self._known(r)), key=lambda r: r["season"]):
            y, club, keys = year(r), r["team_code"], by_name.setdefault(r["player_name"], [])
            near = [k for k in keys if any(abs(y - py) <= 2 for py, _ in people[k])]
            same = [(min(abs(y - py) for py, pc in people[k] if pc == club and abs(y - py) <= 5), k)  # 5: some seasons have no data
                    for k in keys if any(pc == club and abs(y - py) <= 5 for py, pc in people[k])]
            free = [k for k in near if all(py != y for py, _ in people[k])]
            if same:
                key = min(same)[1]
            elif len(keys) == 1 and all(py != y and abs(y - py) <= 20 for py, _ in people[keys[0]]):
                key = keys[0]   # the only person of that name known in the league, with no row this season and a career that spans it
            elif len(free) == 1:
                key = free[0]
            else:
                n = sum(k.startswith("name:") for k in keys)
                key = "name:" + r["player_name"] + (f"#{n}" if n else "")
                keys.append(key)
            people.setdefault(key, []).append((y, club))
            self._idless[id(r)] = key

    def key(self, r: dict) -> str:
        return self._known(r) or self._idless[id(r)]

    def totals(self) -> dict[str, dict]:
        """Sums per player key, plus the teams in order of appearance. A stat no season recorded stays None (SDHL has no hits)."""
        out: dict[str, dict] = {}
        for r in sorted(self.rows, key=lambda r: r["season"]):
            key = self.key(r)
            p = out.setdefault(key, {"name": r["player_name"], "teams": [], "clubs": {}, "uuid": None if key.startswith(("name:", "ath:", "born:")) else key, **{k: None for k in self.SUMMED}})
            for k in self.SUMMED:
                if r[k] is not None:
                    p[k] = (p[k] or 0) + r[k]
            if r["team_code"] not in p["teams"]:
                p["teams"].append(r["team_code"])
            if r.get("team_uuid"):
                p["clubs"][r["team_uuid"]] = (r["team_code"], r["team_uuid"], r["season"])  # rows run oldest first: the latest season wins
        for p in out.values():
            p["clubs"] = list(p["clubs"].values())
        return out

    def careers(self) -> list:
        raise NotImplementedError


class SkaterBook(CareerBook):
    CAREER = SkaterCareer
    SUMMED = ("gp", "tp", "g", "a", "pim", "gwg", "ppg", "sog", "hits", "bks", "plus", "minus", "plus_minus")

    def careers(self) -> list[SkaterCareer]:
        """Best total points (TP) first, each with a 1-based rank. Ice time is averaged per game, so each season's TOI is weighted by games played."""
        toi: dict[str, list] = {}
        for r in self.rows:
            if r["toi_seconds"] is not None and r["gp"]:
                t = toi.setdefault(self.key(r), [0, 0])
                t[0] += r["toi_seconds"] * r["gp"]
                t[1] += r["gp"]
        out = {k: SkaterCareer(**p, toi=round(toi[k][0] / toi[k][1]) if k in toi else None, tppg=round(100 * p["tp"] / p["gp"]) if p["gp"] else 0)
               for k, p in self.totals().items()}
        ranked = sorted(out.values(), key=lambda p: (-p.tp, -p.g, p.gp))
        for i, p in enumerate(ranked, 1):
            p.rank = i
        return ranked


class GoalieBook(CareerBook):
    CAREER = GoalieCareer
    SUMMED = ("gp", "gpi", "svs", "ga", "w", "t", "l", "so", "mip_seconds")

    def careers(self) -> list[GoalieCareer]:
        """Goalies with enough ice time to be ranked in at least one season (the valid_ranking flag) come first, by SVS%
        (the order shl.se uses), each with a 1-based rank; the rest follow unranked. SVS% = saves / shots against; GAA = goals against per 60 minutes."""
        qualified = {self.key(r) for r in self.rows if r["valid_ranking"]}
        out = []
        for k, p in self.totals().items():
            svs, ga = p["svs"] or 0, p["ga"] or 0  # SDHL zero-game goalies have NULL counts
            out.append(GoalieCareer(**p, svs_pct=round(10000 * svs / (svs + ga)) if svs + ga else None,
                                    gaa=round(100 * 3600 * p["ga"] / p["mip_seconds"]) if p["mip_seconds"] else None, qualified=k in qualified))
        ranked = sorted(out, key=lambda p: (not p.qualified, -(p.svs_pct or 0), -p.gp))
        rank = 0
        for p in ranked:
            rank += p.qualified
            p.rank = rank if p.qualified else None
        return ranked


@dataclass(frozen=True)
class Hit:
    kind: str    # 'player', 'team' or 'season'
    label: str
    url: str


class SearchIndex:
    """Finds players, teams and seasons by any words of their name, ignoring case and accents ('skroder' finds 'Skröder').
    Each hit links to its page. Players without a player id have no page, so they are not offered."""
    PER_KIND = 8

    def __init__(self, players: list[tuple], teams: list[tuple], seasons: list[tuple], labels: dict[str, str] | None = None) -> None:
        def entry(kind, league, name, url):  # the label names the league: several have the same club name and season
            return kind, f"{name} ({(labels or {}).get(league, league.upper())})", url, name
        self.entries = ([entry("player", lg, name, player_link(lg, uuid)) for lg, uuid, name in players if uuid]
                        + [entry("team", lg, name, team_link(lg, tid)) for lg, tid, name in teams]
                        + [entry("season", lg, name, season_link(lg, name)) for lg, name in seasons])

    @staticmethod
    def _fold(text: str) -> str:
        """Lower case with accents removed, so 'ö' matches 'o'."""
        decomposed = unicodedata.normalize("NFKD", text.casefold())
        return "".join(c for c in decomposed if not unicodedata.combining(c))

    def find(self, query: str) -> list[Hit]:
        words = self._fold(query).split()
        if not words:
            return []
        out: list[Hit] = []
        for kind in ("player", "team", "season"):
            matches = [Hit(k, label, url) for k, label, url, key in self.entries
                       if k == kind and all(w in self._fold(key) for w in words)]
            out += matches[:self.PER_KIND]
        return out
