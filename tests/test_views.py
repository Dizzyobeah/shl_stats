import sys, pathlib

import pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from counts import GoalieCareer, SkaterCareer, TeamAsset, Title
from models import GameRecord, GoalieGame, SkaterGame
from counts import SkaterBook
from views import THEMES, GoalieGames, GoalieSeasons, GoalieTable, LeaderSpec, PlayerView, SeasonView, search_html, SkaterGames, SkaterSeasons, SkaterTable, TeamGames, TeamView, Theme, TitleChart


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


def test_leader_table_has_a_portrait_column_and_no_profile_column():
    ann = SkaterCareer("Ann", ["AAA"], gp=1, tp=1, uuid="u1", rank=1)
    df = SkaterTable([ann], league="shl", photos={"u1": "http://p/1.png"}).frame()
    assert list(df.columns)[:3] == ["Rank", "Foto", "Spelare"] and "Profil" not in df.columns and df.loc[0, "Spelare"] == "Ann"
    assert df.loc[0, "Foto"] == "http://p/1.png"
    assert "Foto" not in SkaterTable([ann]).frame().columns


def test_leader_html_links_each_name_to_its_player_page_in_the_same_window():
    ann = SkaterCareer("Ann", ["AAA"], gp=1, tp=1, uuid="u1", rank=1)
    bob = SkaterCareer("Bob", ["AAA"], gp=1, tp=0, uuid=None, rank=2)
    page = SkaterTable([ann, bob], league="shl", photos={"u1": "http://p/1.png"}).html(THEME)
    assert '<a href="/player?league=shl&amp;id=u1">Ann</a>' in page and "_top" not in page  # st.html is not iframed: same window
    assert ">Bob<" in page and "<a href=\"/player?league=shl&amp;id=None" not in page  # no id, so no link
    assert '<img src="http://p/1.png"' in page and "Profil" not in page and "Öppna" not in page


def test_leader_html_escapes_names_and_sorts_numbers_by_value():
    odd = SkaterCareer("A<b>&", ["AAA"], gp=10, tp=2, uuid="u9", rank=1)
    page = SkaterTable([odd], league="shl").html(THEME)
    assert "A&lt;b&gt;&amp;" in page and "A<b>" not in page
    assert 'data-v="10"' in page and "addEventListener" in page


SEASON_ROW = {"season": "2024/2025", "stage": "playoffs", "team_code": "SAIK", "gp": 5, "g": 1, "a": 2, "tp": 3, "pim": 0, "plus_minus": 1, "sog": 9, "toi_seconds": 1200,
              "gpi": 5, "svs": 90, "ga": 10, "w": 3, "l": 2, "so": 1, "mip_seconds": 3000, "valid_ranking": True, "t": 0}


def test_season_lines_name_the_stage_and_format_time():
    df = SkaterSeasons([SEASON_ROW]).frame()
    assert list(df.loc[0, ["Säsong", "Serie", "Lag", "GP", "TP", "TOI/GP"]]) == ["2024/2025", "Playoff", "SAIK", 5, 3, "20:00"]
    g = GoalieSeasons([SEASON_ROW]).frame()
    assert (g.loc[0, "SVS%"], g.loc[0, "MIP"]) == (90.0, "50:00")


def test_game_log_lines_show_the_match_and_time_on_ice():
    row = {"played_on": "2026-12-05", "home_team": "Skellefteå", "away_team": "Frölunda", "series": "Regular season", "g": 1, "a": 0, "tp": 1,
           "plus_minus": 1, "pim": 0, "sog": 4, "hits": 2, "toi_seconds": 1408}
    df = SkaterGames([row]).frame()
    assert list(df.loc[0, ["Datum", "Match", "G", "TOI"]]) == ["2026-12-05", "Skellefteå - Frölunda", 1, "23:28"]
    goalie = {**row, "gs": 1, "ga": 3, "soga": 32, "svs": 29, "gaa": 3.1, "svs_pct": 90.63, "gpi": 1, "w": 0, "l": 1, "so": 0}
    assert list(GoalieGames([goalie]).frame().loc[0, ["SOGA", "SVS%"]]) == [32, 90.63]


def test_team_games_show_opponent_venue_and_result_from_the_teams_side():
    g = GameRecord("g", "2026-01-01", "A", "B", home_goals=3, away_goals=2, decided_in="ot", venue="Arena", attendance=8000)
    df = TeamGames([g], "B", {"A": "Alpha", "B": "Beta"}).frame()
    assert list(df.loc[0]) == ["2026-01-01", "Borta", "Alpha", "2-3", "OTL", "Arena", 8000]
    assert list(df.columns) == ["Datum", "H/B", "Motstånd", "Resultat", "Utfall", "Arena", "Publik"]


THEME = THEMES["light"]
PLAYER = {"full_name": "Tobias Normann", "position": "GK", "birth_date": "2001-08-03", "nationality": "NO", "height_cm": 184, "weight_kg": 85}


def test_player_with_goalie_rows_is_a_goalie_even_if_the_skater_table_lists_him_too():
    skater = {**SEASON_ROW, "stage": "regular", "player_name": "T", "player_uuid": "u", "tp": 0}
    goalie = {**SEASON_ROW, "stage": "regular", "player_name": "T", "player_uuid": "u", "season": "2025/2026"}
    view = PlayerView(PLAYER, [skater], [goalie])
    assert view.goalie and view.log_kind is GoalieGame
    assert "SVS%" in view.seasons().columns and "TOI/GP" not in view.seasons().columns
    assert view.bio() == "GK · född 2001-08-03 · NO · 184 cm · 85 kg"


def test_skater_view_and_its_game_log_kind():
    full = {k: 1 for k in SkaterBook.SUMMED}
    view = PlayerView(None, [{**full, "season": "2024/2025", "stage": "regular", "player_name": "Ann", "player_uuid": "u", "team_code": "AAA", "toi_seconds": None}], [], [{"season": "2024/2025"}, {"season": "2023/2024"}])
    assert not view.goalie and view.log_kind is SkaterGame and view.name == "Ann" and view.bio() == ""
    assert list(view.career("regular").columns)[:2] == ["LAG", "GP"]
    assert view.career("playoffs").empty
    assert view.seasons_list() == ["2024/2025", "2023/2024"]


TEAM_STAT = {"season": "2025/2026", "team_uuid": "u", "gf": 77, "sog": 704, "se_pct": 10.94, "svs": 419, "soga": 480, "svs_pct": 87.29,
             "pp_pct": 27.85, "pk_pct": 81.16, "gpg": 3.5, "gapg": 2.77}
STANDING = {"season": "2025/2026", "team_id": "SAIK", "team_name": "Skellefteå", "rank": 3, "gp": 22, "w": 13, "otw": 2, "l": 5, "otl": 2,
            "gf": 77, "ga": 61, "pts": 42}


def test_team_stats_merge_the_team_totals_with_the_standing_of_each_season():
    view = TeamView("shl", "SAIK", "u", [TEAM_STAT], [STANDING, {**STANDING, "season": "1990/1991", "rank": 7, "pts": 30}], [], {})
    df = view.stats_frame()
    assert list(df.columns)[:5] == ["Season", "Rank", "GP", "W", "L"]
    assert list(df["Season"]) == ["2025/2026", "1990/1991"]  # newest first
    first = df.iloc[0]
    assert (first["Rank"], first["Pts"], first["PP%"], first["SOG"], first["GPG"]) == (3, 42, 27.85, 704, 3.5)
    assert pd.isna(df.iloc[1]["SOG"]) and df.iloc[1]["Rank"] == 7  # no team page for 1990/91: the standing still shows


def test_team_view_lists_the_seasons_it_won_newest_first():
    assert TeamView("shl", "SAIK", "u", [], [], ["2025/2026", "2011/2012"], {}).titles() == ["2025/2026", "2011/2012"]
    assert TeamView("shl", "SAIK", "u", [], [], [], {}).titles() == []


def test_team_roster_links_each_player_and_splits_skaters_from_goalies():
    skater = {"player_uuid": "u1", "player_name": "Ann", "gp": 10, "g": 2, "a": 3, "tp": 5, "plus_minus": 1, "pim": 4, "team_code": "SKE"}
    goalie = {"player_uuid": None, "player_name": "Gus", "gp": 3, "gpi": 3, "svs": 70, "ga": 10, "mip_seconds": 3600, "w": 1, "l": 2, "so": 0, "t": 0,
              "team_code": "SKE"}
    page = TeamView("shl", "SAIK", "u", [], [], [], {"2025/2026": ([skater], [goalie])}).roster_html("2025/2026", THEME)
    assert '<a href="/player?league=shl&amp;id=u1">Ann</a>' in page and "Gus" in page and ">Gus<" in page and "Gus</a>" not in page
    assert page.index("Ann") < page.index("Gus") and "SVS%" in page and "TP" in page


def test_season_standings_link_each_team_to_its_page_and_name_the_champion():
    view = SeasonView("shl", "2025/2026", [STANDING], ("SAIK", "Skellefteå"))
    page = view.standings_html(THEME)
    assert '<a href="/team?league=shl&amp;id=SAIK">Skellefteå</a>' in page and "<th" in page
    assert view.champion_line() == "SM champions: Skellefteå"
    assert SeasonView("shl", "2019/2020", [STANDING], None).champion_line() == "No SM champion (no playoffs, or the final was not decided)"


def test_search_results_are_grouped_by_kind_and_each_links_to_its_page():
    from counts import Hit
    page = search_html([Hit("player", "Ann", "/player?league=shl&id=u1"), Hit("team", "Skellefteå", "/team?league=shl&id=SAIK"),
                        Hit("season", "2019/2020", "/season?league=shl&name=2019%2F2020")], THEME)
    assert page.index("Players") < page.index("Teams") < page.index("Seasons")
    assert '<a href="/player?league=shl&amp;id=u1">Ann</a>' in page and '<a href="/team?league=shl&amp;id=SAIK">Skellefteå</a>' in page
    assert search_html([], THEME) == ""
