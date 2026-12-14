"""Presentation without Streamlit: theme tokens, the leader tables and their captions, and the titles chart's HTML.
Streamlit-facing code (ui.py, leaders.py, the pages) only calls these, so they are unit-testable."""
from __future__ import annotations

import html
from dataclasses import asdict, dataclass

import pandas as pd

from counts import GoalieBook, GoalieCareer, SkaterBook, SkaterCareer, TeamAsset, Title
from models import GameRecord, GoalieGame, SkaterGame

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


def _round(v: float | None) -> float | None:
    return round(v, 2) if v is not None else None


SORT_SCRIPT = """
document.querySelectorAll('.lt th.s').forEach(th => th.addEventListener('click', () => {
  const i = th.cellIndex, tb = th.closest('table').tBodies[0];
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
"""


class CareerTable:
    """A leaders table: COLUMNS is [(header, getter)]; the frame is one column per entry."""
    COLUMNS: tuple = ()

    def __init__(self, careers: list, league: str | None = None, photos: dict[str, str] | None = None) -> None:
        self.careers, self.league, self.photos = careers, league, photos or {}

    def frame(self) -> pd.DataFrame:
        df = pd.DataFrame({head: [get(c) for c in self.careers] for head, get in self.COLUMNS}, columns=[h for h, _ in self.COLUMNS])
        if self.league:  # a portrait for each player that has one
            df.insert(1, "Foto", [self.photos.get(c.uuid, "") for c in self.careers])
        return df

    def html(self, theme: Theme) -> str:
        """The table as HTML for st.html (not iframed, so styles are scoped to .lt and the script runs with unsafe_allow_javascript):
        click a header to sort. With a league, each name links to the player's page, in the same window."""
        df = self.frame()
        head = "".join(f'<th class="s">{html.escape(str(h))}</th>' for h in df.columns)
        body = []
        for career, row in zip(self.careers, df.itertuples(index=False)):
            cells = []
            for col, v in zip(df.columns, row):
                text = "" if v is None or (isinstance(v, float) and v != v) else str(v)
                if col == "Foto":
                    cells.append(f'<td><img src="{html.escape(text)}"></td>' if text else "<td></td>")
                    continue
                name = html.escape(text)
                if col == "Spelare" and self.league and career.uuid:
                    name = f'<a href="{html.escape(player_link(self.league, career.uuid))}">{name}</a>'
                cls = ' class="n"' if isinstance(v, (int, float)) and not isinstance(v, bool) else ""
                cells.append(f'<td{cls} data-v="{html.escape(text)}">{name}</td>')
            body.append("<tr>" + "".join(cells) + "</tr>")
        return f"""<style>
.lt{{{theme.variables()}font-family:{FONT};color:var(--fg);font-size:14px;max-height:70vh;overflow:auto}}
.lt table{{border-collapse:collapse;width:100%}}
.lt th,.lt td{{padding:6px 8px;border-bottom:1px solid var(--hair);text-align:left;white-space:nowrap}}
.lt th{{position:sticky;top:0;background:var(--surface);color:var(--mute);font-weight:500;cursor:pointer;user-select:none}}
.lt td.n{{text-align:right}}
.lt td img{{width:36px;height:36px;object-fit:cover;border-radius:50%;display:block}}
.lt a{{color:var(--accent);text-decoration:none}} .lt a:hover{{text-decoration:underline}}
</style>
<div class="lt"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>
<script>{SORT_SCRIPT}</script>"""


def player_link(league: str, uuid: str) -> str:
    """Path of a player's page (player_page.py, url_path 'player')."""
    return f"/player?league={league}&id={uuid}"


def _attr(name: str):
    return lambda c: getattr(c, name)


class SkaterTable(CareerTable):
    COLUMNS = (("Rank", _attr("rank")), ("Spelare", _attr("name")), ("LAG", lambda c: ", ".join(c.teams)),
               ("GP", _attr("gp")), ("TP", _attr("tp")), ("G", _attr("g")), ("A", _attr("a")), ("PIM", _attr("pim")), ("GWG", _attr("gwg")),
               ("PPG", _attr("ppg")), ("SOG", _attr("sog")), ("Hits", _attr("hits")), ("BKS", _attr("bks")), ("+", _attr("plus")),
               ("-", _attr("minus")), ("+/-", _attr("plus_minus")), ("TOI/GP", lambda c: _mmss(c.toi)), ("TPPG", lambda c: round(c.tppg, 2)))


class GoalieTable(CareerTable):
    COLUMNS = (("Rank", _attr("rank")), ("Spelare", _attr("name")), ("LAG", lambda c: ", ".join(c.teams)), ("GP", _attr("gp")),
               ("GPI", _attr("gpi")), ("SVS", _attr("svs")), ("SVS%", lambda c: _round(c.svs_pct)), ("GA", _attr("ga")),
               ("GAA", lambda c: _round(c.gaa)), ("W", _attr("w")), ("T", _attr("t")), ("L", _attr("l")), ("SO", _attr("so")),
               ("MIP", lambda c: _mmss(c.mip_seconds)))


class RowTable:
    """A table over stored rows (dicts from the database): COLUMNS is [(header, key or function of the row)]."""
    COLUMNS: tuple = ()

    def __init__(self, rows: list) -> None:
        self.rows = rows

    def frame(self) -> pd.DataFrame:
        get = lambda col, r: col(r) if callable(col) else r.get(col)
        return pd.DataFrame({head: [get(col, r) for r in self.rows] for head, col in self.COLUMNS}, columns=[h for h, _ in self.COLUMNS])


_toi = lambda r: _mmss(r.get("toi_seconds"))
_pct = lambda r: _round(100 * r["svs"] / (r["svs"] + r["ga"])) if (r.get("svs") or 0) + (r.get("ga") or 0) else None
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
    COLUMNS = _game_head + (("GS", "gs"), ("W", "w"), ("L", "l"), ("GA", "ga"), ("SOGA", "soga"), ("SVS", "svs"), ("SVS%", "svs_pct"), ("SO", "so"))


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
        return pd.DataFrame(rows, columns=["Datum", "H/B", "Motstånd", "Resultat", "Utfall", "Arena", "Publik"])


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

    def seasons_list(self) -> list[str]:
        """Seasons of the game log, newest first."""
        return sorted({r["season"] for r in self.log_rows}, reverse=True)

    def game_log(self, season: str) -> pd.DataFrame:
        return (GoalieGames if self.goalie else SkaterGames)([r for r in self.log_rows if r["season"] == season]).frame()


STAGE = {"regular": "Regular-season", "playoffs": "Playoff"}
GOALIE_RULE = {"shl": "Ranked by SVS% among goalies with enough ice time (shl.se's rule; Swehockey's for 2000/01-2005/06: "
                      "over 40% of the team's game time); others listed after, unranked.",
               "sdhl": "Ranked by SVS% among goalies with over 40% of their team's game time (Swehockey's rule, from its minutes); "
                       "others listed after, unranked."}
GOALIE_START = {"shl": "2000/01 (shl.se from 2006/07, stats.swehockey.se before that)",
                "sdhl": "2011/12 (sdhl.se from 2016/17, stats.swehockey.se before that and for every season's minutes)"}
SDHL_BLANKS = "SDHL has no time-on-ice, hit or blocked-shot data, so those columns are blank"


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
                f"{NAMES[league]}{', playoffs' if stage == 'playoffs' else ''}")

    def caption(self, league: str, stage: str, season: str | None) -> str:
        label, sdhl = STAGE[stage], league == "sdhl"
        if self.kind == "players" and self.current:
            return f"{label} totals for {season}. Updated daily. Click a column to re-sort." + (f" {SDHL_BLANKS}." if sdhl else "")
        if self.kind == "players":
            return (f"{label} career totals across all seasons with recorded stats. Updated daily. Click a column to re-sort. "
                    "Seasons before the player-id era are matched by name, so namesakes may be combined."
                    + (f" {SDHL_BLANKS}; seasons before 2016/17 come partly from stats.swehockey.se." if sdhl else ""))
        if self.current:
            return f"{label} totals for {season}. {GOALIE_RULE[league]} Updated daily."
        return f"{label} career totals. {GOALIE_RULE[league]} Goalie statistics start in {GOALIE_START[league]}. Updated daily."

    def table(self, careers: list[SkaterCareer] | list[GoalieCareer], league: str | None = None, photos: dict[str, str] | None = None) -> CareerTable:
        return (SkaterTable if self.kind == "players" else GoalieTable)(careers, league, photos)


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
