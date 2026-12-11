import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from counts import GoalieCareer, SkaterCareer, TeamAsset, Title
from views import THEMES, GoalieTable, LeaderSpec, SkaterTable, Theme, TitleChart


def test_theme_css_exposes_every_token_as_a_variable():
    css = THEMES["dark"].css()
    assert "--bg:#0a1317" in css and "--on-ink:#0a1317" in css and "--accent:#4599ff" in css and "font-family" in css
    assert Theme.named("dark") is THEMES["dark"] and Theme.named(None) is THEMES["light"] and Theme.named("other") is THEMES["light"]


def test_skater_table_columns_and_rounding():
    ann = SkaterCareer("Ann", ["AAA", "BBB"], gp=10, tp=5, g=2, a=3, pim=1, gwg=0, ppg=1, sog=9, hits=None, bks=None, plus=1, minus=0, plus_minus=1,
                       toi=1138, tppg=0.5, rank=1)
    df = SkaterTable([ann]).frame()
    assert list(df.columns)[:4] == ["Rank", "Spelare", "LAG", "GP"] and df.loc[0, "LAG"] == "AAA, BBB"
    assert df.loc[0, "TOI/GP"] == "18:58" and df.loc[0, "TPPG"] == 0.5 and df.loc[0, "Hits"] is None or df["Hits"].isna().all()


def test_goalie_table_rounds_and_formats_minutes():
    g = GoalieCareer("Gus", ["X"], gp=3, gpi=3, svs=70, ga=10, w=1, t=0, l=2, so=0, mip_seconds=3661, svs_pct=87.5123, gaa=1.2345, qualified=True, rank=1)
    df = GoalieTable([g, GoalieCareer("Hal", ["Y"], mip_seconds=None)]).frame()
    assert (df.loc[0, "SVS%"], df.loc[0, "GAA"], df.loc[0, "MIP"]) == (87.51, 1.23, "61:01") and df.loc[1, "MIP"] == ""
    assert df.loc[1, "SVS%"] is None or df["SVS%"].isna()[1]


def test_empty_tables_are_empty_frames():
    assert SkaterTable([]).frame().empty and GoalieTable([]).frame().empty


def test_leader_titles():
    assert LeaderSpec("players", False).title("shl", "regular") == "Top players, all time (by TP): SHL (Elitserien, men)"
    assert LeaderSpec("goalies", True).title("sdhl", "playoffs") == "Top goalies, current season (by SVS%): SDHL (women), playoffs"


def test_leader_captions_name_stage_season_and_league_notes():
    assert LeaderSpec("players", True).caption("shl", "regular", "2026/2027") == "Regular-season totals for 2026/2027. Updated daily. Click a column to re-sort."
    assert "SDHL has no time-on-ice" in LeaderSpec("players", True).caption("sdhl", "playoffs", "2025/2026")
    assert "from stats.swehockey.se" in LeaderSpec("players", False).caption("sdhl", "regular", None)
    assert "over 40% of their team's game time" in LeaderSpec("goalies", False).caption("sdhl", "regular", None)
    assert LeaderSpec("goalies", False).caption("shl", "playoffs", None).startswith("Playoff career totals. Ranked by SVS%")


def test_title_chart_bars_scale_to_the_leader_and_carry_team_colours():
    board = [Title("1", "Färjestad", ["a", "b"]), Title("2", "Brynäs", ["c"])]
    html = TitleChart(board, {"1": TeamAsset("#009a44", None), "2": TeamAsset("#ffcc00", "data:x")}, THEMES["light"]).html()
    assert "width:100.0%;background:#009a44" in html and "width:50.0%;background:#ffcc00" in html
    assert '<img src="data:x">' in html and "<i style=\"background:#009a44\"></i>" in html and "Färjestad" in html and ":root{--bg:#ffffff" in html


def test_title_chart_unknown_team_gets_grey_and_names_are_escaped():
    html = TitleChart([Title("9", "A&B", ["s"])], {}, THEMES["dark"]).html()
    assert "background:#888" in html and "A&amp;B" in html
