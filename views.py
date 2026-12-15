"""Presentation without Streamlit: theme tokens, the leader tables and their captions, and the titles chart's HTML.
Streamlit-facing code (ui.py, leaders.py, the pages) only calls these, so they are unit-testable."""
from __future__ import annotations

import hashlib
import html
import numbers
from dataclasses import asdict, dataclass

import pandas as pd

from counts import GoalieBook, GoalieCareer, SkaterBook, SkaterCareer, TeamAsset, Title
from urllib.parse import quote
from models import LEAGUES, SERIES_KIND_LABEL, SWE_LEAGUES, GameRecord, GoalieGame, SkaterGame, series_kind

FONT = '"Optimistic VF",Montserrat,Helvetica,Arial,"Noto Sans",sans-serif'
NAMES = {"shl": "SHL (Elitserien, men)", "sdhl": "SDHL (women)"}


@dataclass(frozen=True)
class Theme:
    """Design tokens for the chart iframes (they cannot see Streamlit's theme); same values as .streamlit/config.toml.
    ink/on_ink = the black (white in dark mode) marketing pill button, hair = 1px dividers, mute = quiet text."""
    bg: str
    surface: str
    fg: str
    mute: str
    hair: str
    ink: str
    on_ink: str
    accent: str

    def variables(self) -> str:
        """The tokens as CSS custom properties (declarations only, to put on any selector)."""
        return "".join(f"--{k.replace('_', '-')}:{v};" for k, v in asdict(self).items())

    def css(self) -> str:
        """:root custom properties plus the shared font stack."""
        return ":root{" + self.variables() + "}body{font-family:" + FONT + "}"

    @staticmethod
    def named(name: str | None) -> Theme:
        return THEMES.get(name or "light", THEMES["light"])


THEMES = {
    "light": Theme("#ffffff", "#f1f4f7", "#0a1317", "#5d6c7b", "#ced0d4", "#0a1317", "#ffffff", "#0064e0"),
    "dark": Theme("#0a1317", "#141f26", "#f1f4f7", "#8595a4", "#27343d", "#ffffff", "#0a1317", "#4599ff"),
}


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


def html_table(df: pd.DataFrame, theme: Theme, links: dict[str, list[str | None]] | None = None, markup: dict[str, list[str]] | None = None) -> str:
    """A table as HTML for st.html (not iframed, so its styles are scoped to .lt): click a header to sort, numbers right-aligned.
    `links` maps a column to one href per row (None for no link): the cell's text becomes that link, in the same window.
    `markup` maps a column to ready-made cell HTML per row (already escaped), for a cell with several links.
    A 'Foto' column holds picture URLs. The sort script is keyed by the table's content, so two tables on one page do not clash."""
    links, markup = links or {}, markup or {}
    df = whole(df)
    tid = "t" + hashlib.md5(df.to_json().encode()).hexdigest()[:10]
    head = "".join(f'<th class="s">{html.escape(str(h))}</th>' for h in df.columns)
    body = []
    for i, row in enumerate(df.itertuples(index=False)):
        cells = []
        for col, v in zip(df.columns, row):
            text = "" if v is None or v is pd.NA or (isinstance(v, float) and v != v) else str(v)
            if col == "Foto":
                cells.append(f'<td><img src="{html.escape(text)}"></td>' if text else "<td></td>")
                continue
            label = markup[col][i] if col in markup else html.escape(text)
            if col in links and links[col][i]:
                label = f'<a href="{html.escape(links[col][i])}">{label}</a>'
            cls = ' class="n"' if isinstance(v, numbers.Number) and not isinstance(v, bool) else ""
            cells.append(f'<td{cls} data-v="{html.escape(text)}">{label}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"""<style>
.lt{{{theme.variables()}font-family:{FONT};color:var(--fg);font-size:14px;max-height:70vh;overflow:auto;margin-bottom:1rem}}
.lt table{{border-collapse:collapse;width:100%}}
.lt th,.lt td{{padding:6px 8px;border-bottom:1px solid var(--hair);text-align:left;white-space:nowrap}}
.lt th{{position:sticky;top:0;background:var(--surface);color:var(--mute);font-weight:500;cursor:pointer;user-select:none}}
.lt td.n{{text-align:right}}
.lt td img{{width:36px;height:36px;object-fit:cover;border-radius:50%;display:block}}
.lt a{{color:var(--accent);text-decoration:none}} .lt a:hover{{text-decoration:underline}}
</style>
<div class="lt"><table id="{tid}"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>
<script>{SORT_SCRIPT.replace("TID", tid)}</script>"""


SORT_SCRIPT = """
(() => {
const table = document.getElementById('TID');
if (!table || table.dataset.sortable) return;
table.dataset.sortable = '1';
table.querySelectorAll('th.s').forEach(th => th.addEventListener('click', () => {
  const i = th.cellIndex, tb = table.tBodies[0];
  const asc = th.dataset.asc === '0';  // the first click sorts descending (the best first), then the direction alternates
  th.dataset.asc = asc ? '1' : '0';
  const rows = [...tb.rows].sort((a, b) => {
    const x = a.cells[i].dataset.v ?? '', y = b.cells[i].dataset.v ?? '';
    const nx = parseFloat(x), ny = parseFloat(y);
    const c = !isNaN(nx) && !isNaN(ny) ? nx - ny : x.localeCompare(y, 'sv');
    return asc ? c : -c;
  });
  tb.append(...rows);
}));
})();
"""


class CareerTable:
    """A leaders table: COLUMNS is [(header, getter)]; the frame is one column per entry."""
    COLUMNS: tuple = ()

    def __init__(self, careers: list, league: str | None = None, photos: dict[str, str] | None = None, club_ids: dict[str, str] | None = None) -> None:
        self.careers, self.league, self.photos, self.club_ids = careers, league, photos or {}, club_ids or {}

    def frame(self) -> pd.DataFrame:
        df = pd.DataFrame({head: [get(c) for c in self.careers] for head, get in self.COLUMNS}, columns=[h for h, _ in self.COLUMNS])
        if self.league:  # a portrait for each player that has one
            df.insert(1, "Foto", [self.photos.get(c.uuid, "") for c in self.careers])
        return whole(df)

    def html(self, theme: Theme) -> str:
        """The table as HTML for st.html; with a league, each name links to the player's page, in the same window."""
        links = {"Spelare": [player_link(self.league, c.uuid) if c.uuid else None for c in self.careers]} if self.league else None
        markup = {"LAG": [self._clubs_html(c) for c in self.careers]} if self.league else None
        return html_table(self.frame(), theme, links, markup)

    def _clubs_html(self, career) -> str:
        """The team codes of a career, each linked to the club's page for the latest season the player was there when it has one."""
        linked = {code: team_link(self.league, self.club_ids[key], season) for code, key, season in career.clubs if key in self.club_ids}
        return ", ".join(f'<a href="{html.escape(linked[t])}">{html.escape(t)}</a>' if t in linked else html.escape(t) for t in career.teams)


def player_link(league: str, uuid: str) -> str:
    """Path of a player's page (player_page.py, url_path 'player')."""
    return f"/player?league={league}&id={uuid}"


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

    def html(self, theme: Theme, league: str, club_ids: dict[str, str]) -> str:
        """The table as HTML for st.html; in a table with a 'Lag' column each club links to its page for that row's season (when it has one)."""
        links = {"Lag": [team_link(league, club_ids[r["team_uuid"]], r["season"]) if r.get("team_uuid") in club_ids else None for r in self.rows]}
        return html_table(self.frame(), theme, links)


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
        rows = [(g.played_on, "Hemma" if g.is_home(me) else "Borta", self._opponent(g),
                 f"{g.home_goals}-{g.away_goals}" if g.is_home(me) else f"{g.away_goals}-{g.home_goals}", g.result_for(me), g.venue, g.attendance)
                for g in self.games]
        return whole(pd.DataFrame(rows, columns=["Datum", "H/B", "Motstånd", "Resultat", "Utfall", "Arena", "Publik"]))


class PlayerView:
    """What the player page shows, without Streamlit: a goalie is anyone with goalie rows (goalies also appear in the skater table),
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

    def seasons_html(self, theme: Theme, league: str, club_ids: dict[str, str]) -> str:
        return (GoalieSeasons if self.goalie else SkaterSeasons)(self.rows).html(theme, league, club_ids)

    def seasons_list(self) -> list[str]:
        """Seasons of the game log, newest first."""
        return sorted({r["season"] for r in self.log_rows}, reverse=True)

    def game_log(self, season: str) -> pd.DataFrame:
        return (GoalieGames if self.goalie else SkaterGames)([r for r in self.log_rows if r["season"] == season]).frame()


STAGE = {"regular": "Regular-season", "playoffs": "Playoff"} | {k: SERIES_KIND_LABEL[k] for k in ("final", "direktkval", "direktkval_playoff", "playout", "qualification")}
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


class TitleChart:
    """The titles bar list as HTML for an iframe: team-coloured bars sized against the leader, logo at the tip, the count after it
    (the same look as the race). Rows share the iframe height, so the list fits any screen."""
    GREY = "#888"  # a team the database has no colour for

    def __init__(self, board: list[Title], assets: dict[str, TeamAsset], theme: Theme) -> None:
        self.board, self.assets, self.theme = board, assets, theme

    def _row(self, t: Title) -> str:
        a = self.assets.get(t.team_id) or TeamAsset(self.GREY, None)
        logo = f'<img src="{a.logo}">' if a.logo else f'<i style="background:{a.colour}"></i>'
        width = t.titles / self.board[0].titles * 100
        return (f'<div class="r" title="{html.escape(", ".join(t.seasons))}"><span class="n">{html.escape(t.name)}</span>'
                f'<div class="t"><b style="width:{width}%;background:{a.colour}"></b>{logo}<em>{t.titles}</em></div></div>')

    def html(self) -> str:
        return f"""<style>
{self.theme.css()}
html,body{{margin:0;height:100%;overflow:hidden;background:var(--bg);color:var(--fg);font-size:14px}}
#c{{display:flex;flex-direction:column;height:100%;gap:4px}}
.r{{flex:1;min-height:0;display:flex;align-items:center;gap:12px;font-size:clamp(11px,2.6vh,28px)}}
.n{{width:16%;text-align:right}}
@media(max-width:640px){{.n{{width:30%}}.r{{gap:6px}}}}
.t{{flex:1;height:80%;display:flex;align-items:center;gap:6px;min-width:0}}
.t b{{height:100%;border-radius:4px;flex:none;max-width:calc(100% - 8em)}}
.t img,.t i{{height:100%;aspect-ratio:1;object-fit:contain;flex:none}}
.t em{{font-style:normal;font-weight:700;padding-left:4px}}
</style><div id="c">{"".join(self._row(t) for t in self.board)}</div>"""


def team_link(league: str, team_id: str, season: str | None = None) -> str:
    """Path of a club's page (team_page.py, url_path 'team'); with a season, the page opens that season's players."""
    return f"/team?league={league}&id={quote(team_id, safe='')}" + (f"&season={quote(season, safe='')}" if season else "")


def season_link(league: str, name: str) -> str:
    """Path of a season's page (season_page.py, url_path 'season')."""
    return f"/season?league={league}&name={quote(name, safe='')}"


def club_page_url(league: str, team_uuid: str, owner_instance_id: str) -> str:
    """The club's own page on the league site (its "Till lagsidan" link on the standings table)."""
    return f"{LEAGUES[league].site}/team/{team_uuid}/{owner_instance_id}/overview"


class TeamView:
    """A club's page, without Streamlit: its totals and standing per season (newest first), the seasons it won, and its players per
    season (skaters and goalies of each season, by club uuid). Rows are the database's dicts. `club` is the club's stored page data."""

    def __init__(self, league: str, team_id: str, team_uuid: str | None, team_stats: list[dict], standings: list[dict],
                 seasons_won: list[str], rosters: dict[str, tuple[list[dict], list[dict]]], club: dict | None = None) -> None:
        self.league, self.team_id, self.team_uuid = league, team_id, team_uuid
        self.team_stats, self.standings, self.seasons_won, self.rosters, self.club = team_stats, standings, seasons_won, rosters, club

    def club_html(self, theme: Theme) -> str:
        """The club's facts (founded, titles, address, contacts, staff) with its official page and website; empty without page data."""
        c = self.club
        if not c:
            return ""
        facts = [("Founded", c["founded"]), ("SM gold", c["titles"]), ("Finals", c["finals"]), ("Arena", c["arena"]),
                 ("Address", c["address"]), ("Phone", c["phone"]), ("Email", c["email"]), ("Chairman", c["chairman"]), ("Manager", c["manager"])]
        rows = "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(v)}</dd>" for k, v in facts if v)
        links = []
        if c["owner_instance_id"]:
            url = club_page_url(self.league, c["team_uuid"], c["owner_instance_id"])
            links.append(f'<a href="{html.escape(url)}">Till lagsidan</a>')
        if c["website"]:
            links.append(f'<a href="{html.escape(c["website"])}">Club website</a>')
        return (f'<style>.cl{{{theme.variables()}font-family:{FONT};color:var(--fg)}} .cl dl{{display:grid;grid-template-columns:max-content 1fr;'
                f'gap:.3rem 1rem}} .cl dt{{color:var(--mute)}} .cl dd{{margin:0}} .cl a{{color:var(--accent);margin-right:1rem}}</style>'
                f'<div class="cl"><dl>{rows}</dl><p>{" ".join(links)}</p></div>')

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
        return list(self.seasons_won)

    def roster_seasons(self) -> list[str]:
        """Seasons with a stored roster, newest first."""
        return sorted(self.rosters, reverse=True)

    def roster_html(self, season: str, theme: Theme) -> str:
        """The skaters and then the goalies of one season, each name linked to the player's page."""
        skaters, goalies = self.rosters[season]
        skater_cols = (("Player", "player_name"), ("GP", "gp"), ("G", "g"), ("A", "a"), ("TP", "tp"), ("+/-", "plus_minus"), ("PIM", "pim"))
        goalie_cols = (("Goalie", "player_name"), ("GP", "gp"), ("GPI", "gpi"), ("SVS%", _pct), ("GAA", _gaa), ("W", "w"), ("L", "l"), ("SO", "so"))
        out = []
        for title, rows, cols in (("Skaters", skaters, skater_cols), ("Goalies", goalies, goalie_cols)):
            if not rows:
                continue
            df = pd.DataFrame({head: [(get(r) if callable(get) else r.get(get)) for r in rows] for head, get in cols}, columns=[h for h, _ in cols])
            links = {cols[0][0]: [player_link(self.league, r["player_uuid"]) if r.get("player_uuid") else None for r in rows]}
            out.append(f"<h4>{title}</h4>" + html_table(df, theme, links))
        return "".join(out)


def _gaa(r: dict) -> int | None:
    return rate(round(100 * 3600 * r["ga"] / r["mip_seconds"])) if r.get("mip_seconds") and r.get("ga") is not None else None


class SeasonView:
    """A season's page, without Streamlit: the standings (each club linked to its page) and the SM champion."""

    def __init__(self, league: str, season: str, standings: list[dict], champion: tuple[str, str] | None) -> None:
        self.league, self.season, self.standings, self.champion = league, season, standings, champion

    def standings_html(self, theme: Theme) -> str:
        rows = sorted(self.standings, key=lambda r: r["rank"])
        df = pd.DataFrame([{"Rank": r["rank"], "Team": r["team_name"], "GP": r["gp"], "W": r["w"], "OTW": r["otw"], "L": r["l"], "OTL": r["otl"],
                            "GF": r["gf"], "GA": r["ga"], "Pts": r["pts"]} for r in rows],
                          columns=["Rank", "Team", "GP", "W", "OTW", "L", "OTL", "GF", "GA", "Pts"])
        return html_table(df, theme, {"Team": [team_link(self.league, r["team_id"]) for r in rows]})

    def champion_line(self) -> str:
        if self.champion:
            return f"SM champions: {self.champion[1]}"
        return "No SM champion (no playoffs, or the final was not decided)"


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

    def html(self, theme: Theme, open_first: bool = True) -> str:
        parts = []
        for i, (season, series) in enumerate(self.seasons().items()):
            items = "".join(
                f'<li><a href="{self.URL}{r["series_id"]}" target="_blank" rel="noopener">{html.escape(r["name"])}</a> '
                f'<span class="k">{SERIES_KIND_LABEL[series_kind(r["name"])]}</span>'
                + (f' <span class="rd">read as {self.read[r["series_id"]]}</span>' if r["series_id"] in self.read else "") + "</li>" for r in series)
            parts.append(f'<details{" open" if open_first and i == 0 else ""}><summary>{html.escape(season)} ({len(series)} series)</summary><ul>{items}</ul></details>')
        if not parts:
            return ""
        return (f'<style>.st{{{theme.variables()}font-family:{FONT};color:var(--fg)}} .st a{{color:var(--accent);text-decoration:none}} .st a:hover{{text-decoration:underline}}'
                f' .st summary{{cursor:pointer;font-weight:700;margin:.4rem 0}} .st li{{margin:.25rem 0}} .st .k{{color:var(--mute);font-size:.85em}}'
                f' .st .rd{{font-size:.8em;font-weight:700;border:1px solid var(--hair);border-radius:100px;padding:1px 8px}}</style><div class="st">{"".join(parts)}</div>')


def search_html(hits: list, theme: Theme) -> str:
    """The search results, grouped as players, teams and seasons; each name is a link to its page in the same window."""
    groups = (("player", "Players"), ("team", "Teams"), ("season", "Seasons"))
    parts = []
    for kind, title in groups:
        items = [h for h in hits if h.kind == kind]
        if items:
            links = "".join(f'<li><a href="{html.escape(h.url)}">{html.escape(h.label)}</a></li>' for h in items)
            parts.append(f"<h4>{title}</h4><ul>{links}</ul>")
    if not parts:
        return ""
    return (f'<style>.sr{{{theme.variables()}font-family:{FONT};color:var(--fg)}} .sr a{{color:var(--accent);text-decoration:none}}'
            f' .sr a:hover{{text-decoration:underline}} .sr li{{margin:.3rem 0}}</style><div class="sr">{"".join(parts)}</div>')


def league_label(key: str | None, leagues: dict[str, str]) -> str | None:
    """The sidebar label of the league a link names (?league=sdhl -> 'SDHL'); None for an unknown or missing key."""
    return next((label for label, k in leagues.items() if k == key), None)
