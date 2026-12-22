"""What the pages show, as JSON-ready data (no HTML, no web framework): the leader tables and their captions, the player, team and
season pages' tables, the titles board and the series tree. api.py serves these; the Next.js frontend (web/) draws them.
A table is {"columns": [...], "rows": [[cell, ...]]}; a cell is a value, a link {"text", "href"}, or a list of links (several clubs)."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from counts import GoalieBook, Honours, GoalieCareer, SkaterBook, SkaterCareer, TeamAsset, Title, player_link, team_link
from models import LEAGUES, SERIES_KIND_LABEL, SWE_LEAGUES, Fixture, GameRecord, GoalieGame, SkaterGame, series_kind, zone_of

NAMES = {"shl": "SHL (Elitserien, men)", "sdhl": "SDHL (women)"}
LEAGUE_LABELS = {"shl": "SHL", "sdhl": "SDHL"} | {k: lg.label for k, lg in SWE_LEAGUES.items()}  # the league menu, in this order
# The page each league's landing page stands for: its current standings, on the league's own site (Swehockey for the U19 groups).
STANDINGS_SOURCE = {"shl": "https://www.shl.se/game-stats/standings/standings?count=25", "sdhl": "https://www.sdhl.se/game-stats/standings/standings?count=25",
                    "hockeyallsvenskan": "https://hockeyallsvenskan.se/pages/stats", "hockeyettan": "https://www.hockeyettan.se/tabeller/", **{f"hockeyettan_{k}": "https://www.hockeyettan.se/tabeller/" for k in ("norra", "sodra", "ostra", "vastra")},
                    "ndhl": "https://ndhl.se/tabeller-resultat/", "ndhl_norra": "https://ndhl.se/tabeller-resultat/", "ndhl_sodra": "https://ndhl.se/tabeller-resultat/",
                    "u19": "https://stats.swehockey.se/ScheduleAndResults/Overview/21000",
                    "u19_norra": "https://stats.swehockey.se/ScheduleAndResults/Overview/21000", "u19_sodra": "https://stats.swehockey.se/ScheduleAndResults/Overview/21001"}
EXTRA_STAGES = ("final", "direktkval", "direktkval_playoff", "playout", "qualification")
STAGE_LABELS = {"regular": "Regular season", "playoffs": "Playoffs"} | {k: SERIES_KIND_LABEL[k] for k in EXTRA_STAGES}  # the stage menu


def league_stages(league: str) -> list[str]:
    """The stages a league has stats for: the regular season, the playoffs and the series a Swehockey-only league reads as stages."""
    extra = SWE_LEAGUES[league].extra_kinds if league in SWE_LEAGUES else ()
    return ["regular", "playoffs"] + [k for k in extra if k not in ("regular", "playoff")]


RACE_TITLE = {"shl": "Elitserien/SHL, 1975/76 → now", "sdhl": "SDHL (Riksserien until 2016), 2011/12 → now"} | {k: lg.heading for k, lg in SWE_LEAGUES.items()}
TITLE_CAPTION = {"shl": "Winners of the SM final (from shl.se's playoff games; 2019/20 had no playoffs). Updated daily.",
                 "sdhl": "Winners of the SM final, from 2011/12 (from stats.swehockey.se; the 2019/20 final was stopped). Updated daily.",
                 "winners": "Ranked 1st when the regular season ended (season in progress excluded). Updated daily."}


def _mmss(seconds: int | None) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}" if seconds else ""


# Headers of whole-number counts, ranks and ids (INT64 in the database). Rates and averages (SVS%, GAA, GPG, TPPG, PP%) are not in it.
WHOLE = {"Rank", "GP", "G", "A", "TP", "PIM", "GWG", "PPG", "SHG", "SOG", "Hits", "BKS", "+/-", "+", "-", "GPI", "GS", "SVS", "GA", "W", "T",
         "L", "SO", "OTW", "OTL", "GF", "Pts", "Publik"}


def rate(v: int | None) -> float | None:
    """A stored rate (whole hundredths, see models.hundredths) as the decimal the tables show: 9153 -> 91.53."""
    return None if v is None else round(v / 100, 2)


def whole(df: pd.DataFrame) -> pd.DataFrame:
    """Counts as nullable whole numbers (Int64): an empty cell stays empty and a count never shows as '1.0'."""
    cols = [c for c in df.columns if c in WHOLE]
    return df.astype({c: "Int64" for c in cols}) if cols else df


def _plain(v):
    """A frame value as JSON: numpy numbers as Python numbers, NaN/NA as None."""
    if v is None or v is pd.NA or (isinstance(v, float) and v != v):
        return None
    return v.item() if hasattr(v, "item") else v


def table(df: pd.DataFrame, links: dict[str, list[str | None]] | None = None, parts: dict[str, list] | None = None) -> dict:
    """A frame as a JSON table. `links` maps a column to one href per row (None: no link), so the cell is {"text", "href"};
    `parts` maps a column to a ready-made cell per row (a list of links, for a cell with several clubs). A 'Foto' column holds picture URLs."""
    links, parts, df = links or {}, parts or {}, whole(df)
    rows = []
    for i, row in enumerate(df.itertuples(index=False)):
        cells = []
        for col, v in zip(df.columns, row):
            v = _plain(v)
            if col in parts and parts[col][i] is not None:
                v = parts[col][i]
            elif col in links and links[col][i]:
                v = {"text": "" if v is None else str(v), "href": links[col][i]}
            cells.append(v)
        rows.append(cells)
    return {"columns": list(df.columns), "rows": rows}


class CareerTable:
    """A leaders table: COLUMNS is [(header, getter)]; the frame is one column per entry."""
    COLUMNS: tuple = ()

    def __init__(self, careers: list, league: str | None = None, photos: dict[str, str] | None = None, club_ids: dict[str, str] | None = None) -> None:
        self.careers, self.league, self.photos, self.club_ids = careers, league, photos or {}, club_ids or {}

    def frame(self) -> pd.DataFrame:
        df = pd.DataFrame({head: [get(c) for c in self.careers] for head, get in self.COLUMNS}, columns=[h for h, _ in self.COLUMNS])
        if self.league:  # a leaders table: every league has the column, blank where a player has no portrait
            df.insert(1, "Foto", [self.photos.get(c.uuid, "") for c in self.careers])
        return whole(df)

    def json(self) -> dict:
        """The table; with a league, each name links to the player's page and each team code to its club's page."""
        links = {"Spelare": [player_link(self.league, c.uuid) if c.uuid else None for c in self.careers]} if self.league else None
        parts = {"LAG": [self._clubs(c) for c in self.careers]} if self.league else None
        return table(self.frame(), links, parts)

    def _clubs(self, career) -> list[dict]:
        """The team codes of a career, each linked to the club's page for the latest season the player was there when it has one."""
        linked = {code: team_link(self.league, self.club_ids[key], season) for code, key, season in career.clubs if key in self.club_ids}
        return [{"text": t, "href": linked[t]} if t in linked else {"text": t} for t in career.teams]


def _attr(name: str):
    return lambda c: getattr(c, name)


class SkaterTable(CareerTable):
    COLUMNS = (("Rank", _attr("rank")), ("Spelare", _attr("name")), ("LAG", lambda c: ", ".join(c.teams)),
               ("GP", _attr("gp")), ("TP", _attr("tp")), ("G", _attr("g")), ("A", _attr("a")), ("PIM", _attr("pim")), ("GWG", _attr("gwg")),
               ("PPG", _attr("ppg")), ("SOG", _attr("sog")), ("Hits", _attr("hits")), ("BKS", _attr("bks")), ("+", _attr("plus")),
               ("-", _attr("minus")), ("+/-", _attr("plus_minus")), ("TOI/GP", lambda c: _mmss(c.toi)), ("TPPG", lambda c: rate(c.tppg)))


class GoalieTable(CareerTable):
    COLUMNS = (("Rank", _attr("rank")), ("Spelare", _attr("name")), ("LAG", lambda c: ", ".join(c.teams)), ("GP", _attr("gp")),
               ("GPI", _attr("gpi")), ("SVS", _attr("svs")), ("SVS%", lambda c: rate(c.svs_pct)), ("GA", _attr("ga")),
               ("GAA", lambda c: rate(c.gaa)), ("W", _attr("w")), ("T", _attr("t")), ("L", _attr("l")), ("SO", _attr("so")),
               ("MIP", lambda c: _mmss(c.mip_seconds)))


class RowTable:
    """A table over stored rows (dicts from the database): COLUMNS is [(header, key or function of the row)]."""
    COLUMNS: tuple = ()

    def __init__(self, rows: list) -> None:
        self.rows = rows

    def frame(self) -> pd.DataFrame:
        get = lambda col, r: col(r) if callable(col) else r.get(col)
        return whole(pd.DataFrame({head: [get(col, r) for r in self.rows] for head, col in self.COLUMNS}, columns=[h for h, _ in self.COLUMNS]))

    def json(self, league: str | None = None, club_ids: dict[str, str] | None = None) -> dict:
        """The table; with a league, a 'Lag' column links each club to its page for that row's season (when it has one)."""
        club_ids = club_ids or {}
        links = ({"Lag": [team_link(league, club_ids[r["team_uuid"]], r["season"]) if r.get("team_uuid") in club_ids else None for r in self.rows]}
                 if league else None)
        return table(self.frame(), links)


_toi = lambda r: _mmss(r.get("toi_seconds"))
_pct = lambda r: rate(round(10000 * r["svs"] / (r["svs"] + r["ga"]))) if (r.get("svs") or 0) + (r.get("ga") or 0) else None
_season_head = (("Säsong", "season"), ("Serie", lambda r: STAGE[r["stage"]]), ("Lag", "team_code"), ("GP", "gp"))


class SkaterSeasons(RowTable):
    """One line per season, team and stage of a skater (the player page)."""
    COLUMNS = _season_head + (("G", "g"), ("A", "a"), ("TP", "tp"), ("PIM", "pim"), ("+/-", "plus_minus"), ("SOG", "sog"), ("TOI/GP", _toi))


class GoalieSeasons(RowTable):
    COLUMNS = _season_head + (("GPI", "gpi"), ("SVS", "svs"), ("SVS%", _pct), ("GA", "ga"), ("W", "w"), ("L", "l"), ("SO", "so"),
                              ("MIP", lambda r: _mmss(r.get("mip_seconds"))))


_game_head = (("Datum", lambda r: str(r["played_on"])), ("Match", lambda r: f"{r['home_team']} - {r['away_team']}"), ("Serie", "series"))


class SkaterGames(RowTable):
    """A skater's game log."""
    COLUMNS = _game_head + (("G", "g"), ("A", "a"), ("TP", "tp"), ("+/-", "plus_minus"), ("PIM", "pim"), ("SOG", "sog"), ("Hits", "hits"), ("TOI", _toi))


class GoalieGames(RowTable):
    COLUMNS = _game_head + (("GS", "gs"), ("W", "w"), ("L", "l"), ("GA", "ga"), ("SOGA", "soga"), ("SVS", "svs"), ("SVS%", lambda r: rate(r.get("svs_pct"))), ("SO", "so"))


class TeamGames:
    """One team's games of a season, from its side: opponent, score as goals for-against, and W/L (OT/SO for extra time)."""

    def __init__(self, games: list[GameRecord], team_id: str, names: dict[str, str]) -> None:
        self.games, self.team_id, self.names = games, team_id, names

    def _opponent(self, g: GameRecord) -> str:
        other = g.opponent_of(self.team_id)
        return self.names.get(other) or (g.away_name if g.is_home(self.team_id) else g.home_name) or ""

    def frame(self) -> pd.DataFrame:
        me = self.team_id
        rows = [(str(g.played_on), "Hemma" if g.is_home(me) else "Borta", self._opponent(g),
                 f"{g.home_goals}-{g.away_goals}" if g.is_home(me) else f"{g.away_goals}-{g.home_goals}", g.result_for(me), g.venue, g.attendance)
                for g in self.games]
        return whole(pd.DataFrame(rows, columns=["Datum", "H/B", "Motstånd", "Resultat", "Utfall", "Arena", "Publik"]))


STATE_LABEL = {"scheduled": "", "live": "Live", "final": "Final"}


def todays_games(league: str, fixtures: list[Fixture], assets: dict[str, TeamAsset]) -> dict | None:
    """The day's games as a table, by start time: Time, the clubs (logo before the name, like the standings), the score so far or
    final, its state (Live/Final) and the arena. None when there are none."""
    def club(name: str, team_id: str | None) -> dict:
        a = assets.get(team_id) or TeamAsset.fallback(team_id or name)
        return {"text": name, **({"href": team_link(league, team_id)} if team_id else {}), "logo": a.logo, "colour": a.colour}

    if not fixtures:
        return None
    fixtures = sorted(fixtures, key=lambda f: f.starts or "")
    df = pd.DataFrame([(f.starts or "", f.home_name, f.away_name, "" if f.home_goals is None else f"{f.home_goals}-{f.away_goals}" + (f" {f.decided_in.upper()}" if f.decided_in else ""),
                        STATE_LABEL[f.state], f.venue or "") for f in fixtures], columns=["Time", "Home", "Away", "Result", "Status", "Arena"])
    return table(df, parts={"Home": [club(f.home_name, f.home_id) for f in fixtures], "Away": [club(f.away_name, f.away_id) for f in fixtures]})


class PlayerView:
    """What the player page shows: a goalie is anyone with goalie rows (goalies also appear in the skater table),
    and the game log is that kind's."""

    def __init__(self, profile: dict | None, skater_rows: list[dict], goalie_rows: list[dict], log_rows: list[dict] | None = None) -> None:
        self.profile = profile or {}
        self.goalie = bool(goalie_rows)
        self.rows = goalie_rows if self.goalie else skater_rows
        self.log_rows = log_rows or []

    @property
    def log_kind(self) -> type:
        return GoalieGame if self.goalie else SkaterGame

    @property
    def name(self) -> str:
        return self.profile.get("full_name") or (self.rows[0]["player_name"] if self.rows else "")

    def bio(self) -> str:
        p = self.profile
        parts = [p.get("position"), f"född {p['birth_date']}" if p.get("birth_date") else None, p.get("nationality"),
                 f"{p['height_cm']} cm" if p.get("height_cm") else None, f"{p['weight_kg']} kg" if p.get("weight_kg") else None]
        return " · ".join(x for x in parts if x)

    def career(self, stage: str) -> pd.DataFrame:
        """Career totals of one stage (the leader table's columns, without rank and name)."""
        rows = [r for r in self.rows if r["stage"] == stage]
        book = (GoalieBook if self.goalie else SkaterBook)(rows)
        table = (GoalieTable if self.goalie else SkaterTable)(book.careers())
        return table.frame().drop(columns=["Rank", "Spelare"])

    def seasons(self) -> pd.DataFrame:
        return (GoalieSeasons if self.goalie else SkaterSeasons)(self.rows).frame()

    def seasons_table(self, league: str, club_ids: dict[str, str]) -> dict:
        return (GoalieSeasons if self.goalie else SkaterSeasons)(self.rows).json(league, club_ids)

    def seasons_list(self) -> list[str]:
        """Seasons of the game log, newest first."""
        return sorted({r["season"] for r in self.log_rows}, reverse=True)

    def game_log(self, season: str) -> pd.DataFrame:
        return (GoalieGames if self.goalie else SkaterGames)([r for r in self.log_rows if r["season"] == season]).frame()


STAGE = {"regular": "Regular-season", "playoffs": "Playoff"} | {k: SERIES_KIND_LABEL[k] for k in EXTRA_STAGES}
GOALIE_RULE = {"shl": "Ranked by SVS% among goalies with enough ice time (shl.se's rule; Swehockey's for 2000/01-2005/06: "
                      "over 40% of the team's game time); others listed after, unranked.",
               "sdhl": "Ranked by SVS% among goalies with over 40% of their team's game time (Swehockey's rule, from its minutes); "
                       "others listed after, unranked."}
GOALIE_START = {"shl": "2000/01 (shl.se from 2006/07, stats.swehockey.se before that)",
                "sdhl": "2011/12 (sdhl.se from 2016/17, stats.swehockey.se before that and for every season's minutes)"}
SDHL_BLANKS = "SDHL has no time-on-ice, hit or blocked-shot data, so those columns are blank"
# The Swehockey-only leagues (models.SWE_LEAGUES): every number is Swehockey's, with its minutes-based 40% goalie rule and no time-on-ice or hits.
NAMES |= {k: lg.label for k, lg in SWE_LEAGUES.items()}
GOALIE_RULE |= {k: GOALIE_RULE["sdhl"] for k in SWE_LEAGUES}
GOALIE_START |= {k: f"{lg.since} (stats.swehockey.se)" for k, lg in SWE_LEAGUES.items()}
BLANKS = {"sdhl": SDHL_BLANKS} | {k: "stats.swehockey.se has no time-on-ice, hit or blocked-shot data, so those columns are blank" for k in SWE_LEAGUES}
CAREER_NOTE = {"sdhl": "seasons before 2016/17 come partly from stats.swehockey.se"} | {k: "every season comes from stats.swehockey.se" for k in SWE_LEAGUES}


@dataclass(frozen=True)
class LeaderSpec:
    """One of the four leader pages: players or goalies, all time or the current season."""
    kind: str       # 'players' or 'goalies'
    current: bool

    @property
    def metric(self) -> str:
        return "TP" if self.kind == "players" else "SVS%"

    def title(self, league: str, stage: str) -> str:
        return (f"Top {self.kind}, {'current season' if self.current else 'all time'} (by {self.metric}): "
                f"{NAMES[league]}{'' if stage == 'regular' else ', playoffs' if stage == 'playoffs' else ', ' + STAGE[stage].lower()}")

    def caption(self, league: str, stage: str, season: str | None) -> str:
        label, blanks = STAGE[stage], BLANKS.get(league)
        if self.kind == "players" and self.current:
            return f"{label} totals for {season}. Updated daily. Click a column to re-sort." + (f" {blanks}." if blanks else "")
        if self.kind == "players":
            return (f"{label} career totals across all seasons with recorded stats. Updated daily. Click a column to re-sort. "
                    "Seasons before the player-id era are matched by name, so namesakes may be combined."
                    + (f" {blanks}; {CAREER_NOTE[league]}." if blanks else ""))
        if self.current:
            return f"{label} totals for {season}. {GOALIE_RULE[league]} Updated daily."
        return f"{label} career totals. {GOALIE_RULE[league]} Goalie statistics start in {GOALIE_START[league]}. Updated daily."

    def table(self, careers: list[SkaterCareer] | list[GoalieCareer], league: str | None = None, photos: dict[str, str] | None = None,
              club_ids: dict[str, str] | None = None) -> CareerTable:
        return (SkaterTable if self.kind == "players" else GoalieTable)(careers, league, photos, club_ids)


def title_rows(board: list[Title], assets: dict[str, TeamAsset]) -> list[dict]:
    """The titles board for the chart: each team's count and seasons with its bar colour (its fallback colour if unknown) and logo route."""
    return [{"team_id": t.team_id, "name": t.name, "titles": t.titles, "seasons": t.seasons, "colour": a.colour, "logo": a.logo}
            for t in board for a in [assets.get(t.team_id) or TeamAsset.fallback(t.team_id)]]


def club_page_url(league: str, team_uuid: str, owner_instance_id: str) -> str:
    """The club's own page on the league site (its "Till lagsidan" link)."""
    return f"{LEAGUES[league].site}/team/{team_uuid}/{owner_instance_id}/overview"


class TeamView:
    """A club's page: its totals and standing per season (newest first), the seasons it won, and its players per
    season (skaters and goalies of each season, by club uuid). Rows are the database's dicts. `club` is the club's stored page data."""

    def __init__(self, league: str, team_id: str, team_uuid: str | None, team_stats: list[dict], standings: list[dict],
                 honours: Honours, rosters: dict[str, tuple[list[dict], list[dict]]], club: dict | None = None) -> None:
        self.league, self.team_id, self.team_uuid = league, team_id, team_uuid
        self.team_stats, self.standings, self.honours, self.rosters, self.club_row = team_stats, standings, honours, rosters, club

    def club(self) -> dict | None:
        """The club's facts (founded, SM gold and finals from our own results, address, contacts, staff) and links to its official page
        and website; None without page data and without honours."""
        c = self.club_row or {}
        facts = [("Founded", c.get("founded")), ("SM gold", self.honours.gold_line()), ("Finals", self.honours.final_line()), ("Arena", c.get("arena")),
                 ("Address", c.get("address")), ("Phone", c.get("phone")), ("Email", c.get("email")), ("Chairman", c.get("chairman")), ("Manager", c.get("manager"))]
        links = []
        if c.get("owner_instance_id"):
            links.append({"text": "Till lagsidan", "href": club_page_url(self.league, c["team_uuid"], c["owner_instance_id"])})
        if c.get("website"):
            links.append({"text": "Club website", "href": c["website"]})
        shown = [[k, v] for k, v in facts if v]
        return {"facts": shown, "links": links} if shown or links else None

    def stats_frame(self) -> pd.DataFrame:
        """One row per season: the standing (rank, games, record, goals, points) and the team totals where the league site has them."""
        standing = {r["season"]: r for r in self.standings}
        stats = {r["season"]: r for r in self.team_stats}
        rows = []
        for season in sorted(set(standing) | set(stats), reverse=True):
            st, ts = standing.get(season, {}), stats.get(season, {})
            rows.append({"Season": season, "Rank": st.get("rank"), "GP": st.get("gp"), "W": st.get("w"), "L": st.get("l"), "Pts": st.get("pts"),
                         "GF": st.get("gf"), "GA": st.get("ga"), "PP%": rate(ts.get("pp_pct")), "PK%": rate(ts.get("pk_pct")), "SOG": ts.get("sog"),
                         "SVS%": rate(ts.get("svs_pct")), "GPG": rate(ts.get("gpg")), "GAPG": rate(ts.get("gapg"))})
        return whole(pd.DataFrame(rows, columns=["Season", "Rank", "GP", "W", "L", "Pts", "GF", "GA", "PP%", "PK%", "SOG", "SVS%", "GPG", "GAPG"]))

    def titles(self) -> list[str]:
        return list(self.honours.golds)

    def roster_seasons(self) -> list[str]:
        """Seasons with a stored roster, newest first."""
        return sorted(self.rosters, reverse=True)

    def roster(self, season: str) -> dict:
        """The skaters and the goalies of one season (None for a side with no rows), each name linked to the player's page."""
        skaters, goalies = self.rosters.get(season, ([], []))
        skater_cols = (("Player", "player_name"), ("GP", "gp"), ("G", "g"), ("A", "a"), ("TP", "tp"), ("+/-", "plus_minus"), ("PIM", "pim"))
        goalie_cols = (("Goalie", "player_name"), ("GP", "gp"), ("GPI", "gpi"), ("SVS%", _pct), ("GAA", _gaa), ("W", "w"), ("L", "l"), ("SO", "so"))
        out = {}
        for side, rows, cols in (("skaters", skaters, skater_cols), ("goalies", goalies, goalie_cols)):
            df = pd.DataFrame({head: [(get(r) if callable(get) else r.get(get)) for r in rows] for head, get in cols}, columns=[h for h, _ in cols])
            links = {cols[0][0]: [player_link(self.league, r["player_uuid"]) if r.get("player_uuid") else None for r in rows]}
            out[side] = table(df, links) if rows else None
        return out


def _gaa(r: dict) -> int | None:
    return rate(round(100 * 3600 * r["ga"] / r["mip_seconds"])) if r.get("mip_seconds") and r.get("ga") is not None else None


CUP_ORDER = {"playoff": 0, "playout": 1}  # a landing page lists the playoffs, then the play-out


def cup_sections(rows: list[dict]) -> list[dict]:
    """The playoff trees of a season (Store.cup_rows) as page sections, one per series: the playoffs first, then the play-out; each tree's latest
    round on top, as on the leagues' own pages."""
    series: dict[int, dict] = {}
    for r in rows:
        sec = series.setdefault(r["series_id"], {"title": r["series"], "rounds": {}})
        sec["rounds"].setdefault(r["round"], []).append({k: r[k] for k in ("tie", "home", "away", "score")})
    ordered = sorted(series.values(), key=lambda s: CUP_ORDER.get(series_kind(s["title"]), len(CUP_ORDER)))
    return [{"title": s["title"], "rounds": [{"name": n, "ties": t} for n, t in reversed(s["rounds"].items())]} for s in ordered]


class SeasonView:
    """A season's page: the standings (each club linked to its page) and the SM champion."""

    def __init__(self, league: str, season: str, standings: list[dict], champion: tuple[str, str] | None,
                 assets: dict[str, TeamAsset] | None = None) -> None:
        self.league, self.season, self.standings_rows, self.champion, self.assets = league, season, standings, champion, assets or {}

    def standings(self, grouped: bool | None = None) -> dict:
        """The table; a merged league's season (rows with a group) also shows the Group, each group ranked on its own (`grouped=False`: not)."""
        rows = sorted(self.standings_rows, key=lambda r: (r.get("grp", ""), r["rank"]))
        grouped = any(r.get("grp") for r in rows) if grouped is None else grouped
        columns = ["Rank", *(["Group"] if grouped else []), "Team", "GP", "W", "OTW", "L", "OTL", "GF", "GA", "Pts"]
        df = pd.DataFrame([{"Rank": r["rank"], "Group": r.get("grp", ""), "Team": r["team_name"], "GP": r["gp"], "W": r["w"], "OTW": r["otw"],
                            "L": r["l"], "OTL": r["otl"], "GF": r["gf"], "GA": r["ga"], "Pts": r["pts"]} for r in rows], columns=columns)
        clubs = [{"text": r["team_name"], "href": team_link(self.league, r["team_id"]), **self._mark(r["team_id"]), **self._zone(r)} for r in rows]
        return table(df, parts={"Team": clubs})

    def _zone(self, row: dict) -> dict:
        """The zone a club's place is in (the frontend draws it as a coloured bar on the row); nothing for a place outside every zone."""
        zone = zone_of(self.league, self.season, row["rank"])
        return {"zone": zone} if zone else {}

    def _mark(self, team_id: str) -> dict:
        """What the frontend draws before a club's name: its logo route, and its colour for the dot a logo-less club gets."""
        a = self.assets.get(team_id) or TeamAsset.fallback(team_id)
        return {"logo": a.logo, "colour": a.colour}

    def group_tables(self, label: str) -> list[tuple[str, dict]]:
        """One titled table per group ('Hockeyettan Norra'), each ranked on its own; a league without groups has the one table, titled `label`."""
        groups = sorted({r.get("grp", "") for r in self.standings_rows})
        return [(f"{label} {g}" if g else label, SeasonView(self.league, self.season, [r for r in self.standings_rows if r.get("grp", "") == g], None, self.assets)
                 .standings(grouped=False)) for g in groups]

    def champion_line(self) -> str:
        if self.champion:
            return f"{'Playoff winner' if self.league in SWE_LEAGUES else 'SM champions'}: {self.champion[1]}"
        return "No playoff winner (no playoffs, or the final was not decided)" if self.league in SWE_LEAGUES else "No SM champion (no playoffs, or the final was not decided)"


class SeriesTree:
    """A Swehockey-only league's menu tree: each season (newest first) with the series of its menu, in menu order, each tagged with
    what it is (models.series_kind), linked to its page on stats.swehockey.se, and marked where the app reads it as the regular season or
    the playoffs. `rows` are Store.swe_series rows; `read` maps a series id to 'regular season' or 'playoffs' (see season.swe_regular/swe_playoff)."""
    URL = "https://stats.swehockey.se/ScheduleAndResults/Overview/"

    def __init__(self, rows: list[dict], read: dict[int, str]) -> None:
        self.rows, self.read = rows, read

    def seasons(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for r in self.rows:
            out.setdefault(r["season"], []).append(r)
        return out

    def json(self) -> list[dict]:
        """Each season with its series: name, page on stats.swehockey.se, kind, and what the app reads it as (None if not read)."""
        return [{"season": season, "series": [{"name": r["name"], "url": f"{self.URL}{r['series_id']}", "kind": SERIES_KIND_LABEL[series_kind(r["name"])],
                                               "read": self.read.get(r["series_id"])} for r in series]}
                for season, series in self.seasons().items()]
