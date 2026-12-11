"""Presentation without Streamlit: theme tokens, the leader tables and their captions, and the titles chart's HTML.
Streamlit-facing code (ui.py, leaders.py, the pages) only calls these, so they are unit-testable."""
from __future__ import annotations

import html
from dataclasses import asdict, dataclass

import pandas as pd

from counts import GoalieCareer, SkaterCareer, TeamAsset, Title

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

    def css(self) -> str:
        """:root custom properties plus the shared font stack."""
        return ":root{" + "".join(f"--{k.replace('_', '-')}:{v};" for k, v in asdict(self).items()) + "}body{font-family:" + FONT + "}"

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


class CareerTable:
    """A leaders table: COLUMNS is [(header, getter)]; the frame is one column per entry."""
    COLUMNS: tuple = ()

    def __init__(self, careers: list) -> None:
        self.careers = careers

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame({head: [get(c) for c in self.careers] for head, get in self.COLUMNS}, columns=[h for h, _ in self.COLUMNS])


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

    def table(self, careers: list[SkaterCareer] | list[GoalieCareer]) -> CareerTable:
        return (SkaterTable if self.kind == "players" else GoalieTable)(careers)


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
