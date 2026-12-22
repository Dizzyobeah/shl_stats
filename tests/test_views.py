import sys, pathlib

import pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from counts import GoalieCareer, SkaterCareer, TeamAsset, Title, fallback_colour
from models import GameRecord, GoalieGame, SkaterGame
from counts import SkaterBook
from counts import Honours
from views import LEAGUE_LABELS, STAGE_LABELS, GoalieGames, cup_sections, GoalieSeasons, GoalieTable, LeaderSpec, PlayerView, SeasonView, SeriesTree, club_page_url, league_stages, rate, table, title_rows, whole, SkaterGames, SkaterSeasons, SkaterTable, TeamGames, TeamView


def test_table_is_columns_and_rows_with_numbers_kept_blanks_as_none_and_link_cells():
    df = pd.DataFrame({"Rank": [1, None], "Name": ["Ann", "Bob"], "SVS%": [91.5, float("nan")]})
    out = table(df, links={"Name": ["/shl/player/u1", None]}, parts={"Rank": [None, [{"text": "x", "href": "/y"}]]})
    assert out["columns"] == ["Rank", "Name", "SVS%"]
    assert out["rows"][0] == [1, {"text": "Ann", "href": "/shl/player/u1"}, 91.5]
    assert out["rows"][1] == [[{"text": "x", "href": "/y"}], "Bob", None]  # parts replace the cell; no link: plain text; NaN: None
    assert isinstance(out["rows"][0][0], int)  # Int64 counts come out as plain ints, ready for JSON


def test_skater_table_columns_and_rounding():
    ann = SkaterCareer("Ann", ["AAA", "BBB"], gp=10, tp=5, g=2, a=3, pim=1, gwg=0, ppg=1, sog=9, hits=None, bks=None, plus=1, minus=0, plus_minus=1,
                       toi=1138, tppg=50, rank=1)
    df = SkaterTable([ann]).frame()
    assert list(df.columns)[:4] == ["Rank", "Spelare", "LAG", "GP"] and df.loc[0, "LAG"] == "AAA, BBB"
    assert df.loc[0, "TOI/GP"] == "18:58" and df.loc[0, "TPPG"] == 0.5 and df.loc[0, "Hits"] is None or df["Hits"].isna().all()


def test_goalie_table_rounds_and_formats_minutes():
    g = GoalieCareer("Gus", ["X"], gp=3, gpi=3, svs=70, ga=10, w=1, t=0, l=2, so=0, mip_seconds=3661, svs_pct=8751, gaa=123, qualified=True, rank=1)
    df = GoalieTable([g, GoalieCareer("Hal", ["Y"], mip_seconds=None)]).frame()
    assert (df.loc[0, "SVS%"], df.loc[0, "GAA"], df.loc[0, "MIP"]) == (87.51, 1.23, "61:01") and df.loc[1, "MIP"] == ""
    assert pd.isna(df.loc[1, "SVS%"])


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


def test_title_rows_carry_count_seasons_colour_and_logo_with_the_fallback_colour_for_an_unknown_team():
    board = [Title("1", "Färjestad", ["a", "b"]), Title("9", "Nobody", ["c"])]
    rows = title_rows(board, {"1": TeamAsset("#009a44", "/logo/1")})
    assert rows[0] == {"team_id": "1", "name": "Färjestad", "titles": 2, "seasons": ["a", "b"], "colour": "#009a44", "logo": "/logo/1"}
    assert rows[1]["colour"] == fallback_colour("9") and rows[1]["logo"] is None


def test_leader_table_has_a_portrait_column_and_no_profile_column():
    ann = SkaterCareer("Ann", ["AAA"], gp=1, tp=1, uuid="u1", rank=1)
    df = SkaterTable([ann], league="shl", photos={"u1": "http://p/1.png"}).frame()
    assert list(df.columns)[:3] == ["Rank", "Foto", "Spelare"] and "Profil" not in df.columns and df.loc[0, "Spelare"] == "Ann"
    assert df.loc[0, "Foto"] == "http://p/1.png"
    assert "Foto" not in SkaterTable([ann]).frame().columns  # a player's own page has no league, so no photo column


def test_leader_json_links_each_name_to_its_player_page():
    ann = SkaterCareer("Ann", ["AAA"], gp=1, tp=1, uuid="u1", rank=1)
    bob = SkaterCareer("Bob", ["AAA"], gp=1, tp=0, uuid=None, rank=2)
    out = SkaterTable([ann, bob], league="shl", photos={"u1": "http://p/1.png"}).json()
    name = out["columns"].index("Spelare")
    assert out["rows"][0][name] == {"text": "Ann", "href": "/shl/player/u1"} and out["rows"][1][name] == "Bob"  # no id, so no link
    assert out["rows"][0][out["columns"].index("Foto")] == "http://p/1.png"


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
    goalie = {**row, "gs": 1, "ga": 3, "soga": 32, "svs": 29, "gaa": 310, "svs_pct": 9063, "gpi": 1, "w": 0, "l": 1, "so": 0}
    assert list(GoalieGames([goalie]).frame().loc[0, ["SOGA", "SVS%"]]) == [32, 90.63]


def test_team_games_show_opponent_venue_and_result_from_the_teams_side():
    g = GameRecord("g", "2026-01-01", "A", "B", home_goals=3, away_goals=2, decided_in="ot", venue="Arena", attendance=8000)
    df = TeamGames([g], "B", {"A": "Alpha", "B": "Beta"}).frame()
    assert list(df.loc[0]) == ["2026-01-01", "Borta", "Alpha", "2-3", "OTL", "Arena", 8000]
    assert list(df.columns) == ["Datum", "H/B", "Motstånd", "Resultat", "Utfall", "Arena", "Publik"]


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


TEAM_STAT = {"season": "2025/2026", "team_uuid": "u", "gf": 77, "sog": 704, "se_pct": 1094, "svs": 419, "soga": 480, "svs_pct": 8729,
             "pp_pct": 2785, "pk_pct": 8116, "gpg": 350, "gapg": 277}  # rates in hundredths, as stored
STANDING = {"season": "2025/2026", "team_id": "SAIK", "team_name": "Skellefteå", "rank": 3, "gp": 22, "w": 13, "otw": 2, "l": 5, "otl": 2,
            "gf": 77, "ga": 61, "pts": 42}


def test_team_stats_merge_the_team_totals_with_the_standing_of_each_season():
    view = TeamView("shl", "SAIK", "u", [TEAM_STAT], [STANDING, {**STANDING, "season": "1990/1991", "rank": 7, "pts": 30}], Honours(), {})
    df = view.stats_frame()
    assert list(df.columns)[:5] == ["Season", "Rank", "GP", "W", "L"]
    assert list(df["Season"]) == ["2025/2026", "1990/1991"]  # newest first
    first = df.iloc[0]
    assert (first["Rank"], first["Pts"], first["PP%"], first["SOG"], first["GPG"]) == (3, 42, 27.85, 704, 3.5)
    assert pd.isna(df.iloc[1]["SOG"]) and df.iloc[1]["Rank"] == 7  # no team page for 1990/91: the standing still shows


def test_team_view_lists_the_seasons_it_won_newest_first():
    assert TeamView("shl", "SAIK", "u", [], [], Honours(("2025/2026", "2011/2012"), ()), {}).titles() == ["2025/2026", "2011/2012"]
    assert TeamView("shl", "SAIK", "u", [], [], Honours(), {}).titles() == []


def test_team_roster_links_each_player_and_splits_skaters_from_goalies():
    skater = {"player_uuid": "u1", "player_name": "Ann", "gp": 10, "g": 2, "a": 3, "tp": 5, "plus_minus": 1, "pim": 4, "team_code": "SKE"}
    goalie = {"player_uuid": None, "player_name": "Gus", "gp": 3, "gpi": 3, "svs": 70, "ga": 10, "mip_seconds": 3600, "w": 1, "l": 2, "so": 0, "t": 0,
              "team_code": "SKE"}
    roster = TeamView("shl", "SAIK", "u", [], [], Honours(), {"2025/2026": ([skater], [goalie])}).roster("2025/2026")
    assert roster["skaters"]["rows"][0][0] == {"text": "Ann", "href": "/shl/player/u1"} and "TP" in roster["skaters"]["columns"]
    assert roster["goalies"]["rows"][0][0] == "Gus" and "SVS%" in roster["goalies"]["columns"]
    assert TeamView("shl", "SAIK", "u", [], [], Honours(), {"2025/2026": ([skater], [])}).roster("2025/2026")["goalies"] is None


def test_season_standings_link_each_team_to_its_page_and_name_the_champion():
    view = SeasonView("shl", "2025/2026", [STANDING], ("SAIK", "Skellefteå"))
    out = view.standings()
    cell = out["rows"][0][out["columns"].index("Team")]
    assert cell["text"] == "Skellefteå" and cell["href"] == "/shl/team/SAIK"
    assert view.champion_line() == "SM champions: Skellefteå"
    assert SeasonView("shl", "2019/2020", [STANDING], None).champion_line() == "No SM champion (no playoffs, or the final was not decided)"
    assert SeasonView("hockeyallsvenskan", "2025/2026", [STANDING], ("A", "IF Björklöven")).champion_line() == "Playoff winner: IF Björklöven"  # not an SM title


CLUB_ROW = {"team_uuid": "50e6-50e6DYeWM", "owner_instance_id": "saik1_saik", "founded": "1921", "titles": "3 st (1978, 2013, 2014)",
            "finals": None, "address": None, "phone": "0910-79 20 00", "email": None, "chairman": "Kenneth Fahlgren", "manager": "Pea Israelsson",
            "website": "http://www.skellefteaaik.se/", "arena": None}


def test_club_section_shows_the_facts_and_links_to_the_official_club_page_and_the_club_website():
    club = TeamView("shl", "SAIK", "50e6-50e6DYeWM", [], [], Honours(), {}, club=CLUB_ROW).club()
    assert ["Founded", "1921"] in club["facts"] and ["Chairman", "Kenneth Fahlgren"] in club["facts"] and ["Phone", "0910-79 20 00"] in club["facts"]
    assert {"text": "Till lagsidan", "href": "https://www.shl.se/team/50e6-50e6DYeWM/saik1_saik/overview"} in club["links"]
    assert {"text": "Club website", "href": "http://www.skellefteaaik.se/"} in club["links"]
    assert "Arena" not in [k for k, _ in club["facts"]]  # an empty field is left out, not shown as blank
    assert TeamView("shl", "SAIK", "u", [], [], Honours(), {}).club() is None  # no club page stored: no section


def test_official_club_page_url_is_on_the_league_site_of_the_league():
    assert club_page_url("sdhl", "4b32-ebbfwH5fA", "sde1_sde") == "https://www.sdhl.se/team/4b32-ebbfwH5fA/sde1_sde/overview"


def test_whole_number_columns_stay_whole_even_with_empty_rows():
    df = pd.DataFrame({"Rank": [1, None, 3], "GP": [10, 2, None], "SVS%": [9150, None, 8800]})
    out = whole(df)
    assert str(out["Rank"].dtype) == "Int64" and str(out["GP"].dtype) == "Int64"
    assert list(out.columns)[2] == "SVS%" and str(out["SVS%"].dtype) == "float64"  # only counts are forced whole; rates pass through


def test_leader_and_team_tables_show_rank_and_counts_without_decimals():
    goalie = GoalieCareer("Ann", ["SKE"], gp=2, svs=10, ga=2, rank=None)
    ranked = GoalieCareer("Gus", ["SKE"], gp=3, svs=30, ga=3, rank=1)
    out = GoalieTable([ranked, goalie]).json()
    assert out["rows"][0][0] == 1 and isinstance(out["rows"][0][0], int) and out["rows"][1][0] is None
    df = TeamView("shl", "SAIK", "u", [], [{"season": "2025/2026", "team_id": "SAIK", "rank": 1, "gp": 52, "w": 30, "l": 10, "pts": 108,
                                             "gf": 182, "ga": 121}], [], {}).stats_frame()
    assert str(df["Rank"].dtype) == "Int64" and str(df["GP"].dtype) == "Int64"


def test_rates_are_stored_hundredths_and_show_as_decimals():
    assert rate(9153) == 91.53 and rate(310) == 3.1 and rate(None) is None



def test_career_rates_are_whole_hundredths_all_the_way_to_the_table():
    g = GoalieCareer("Gus", ["X"], gp=3, gpi=3, svs=70, ga=10, mip_seconds=3661, svs_pct=8751, gaa=123, qualified=True, rank=1)
    frame = GoalieTable([g]).frame()
    assert frame.loc[0, "SVS%"] == 87.51 and frame.loc[0, "GAA"] == 1.23


def test_leader_team_cells_link_each_club_to_its_page_for_the_season():
    ann = SkaterCareer("Ann", ["SKE", "HV71"], gp=2, clubs=[("SKE", "c1", "2025/2026"), ("HV71", "c2", "2024/2025")])
    out = SkaterTable([ann], "shl", None, club_ids={"c1": "SAIK"}).json()
    assert out["rows"][0][out["columns"].index("LAG")] == [{"text": "SKE", "href": "/shl/team/SAIK?season=2025%2F2026"}, {"text": "HV71"}]  # no page: plain


def test_player_season_table_links_each_club_for_that_row_season():
    rows = [{"season": "2024/2025", "stage": "regular", "team_code": "SKE", "team_uuid": "c1", "gp": 5, "g": 1, "a": 1, "tp": 2, "pim": 0, "plus_minus": 0, "sog": 3, "toi_seconds": None},
            {"season": "2023/2024", "stage": "regular", "team_code": "XXX", "team_uuid": "gone", "gp": 4, "g": 0, "a": 0, "tp": 0, "pim": 0, "plus_minus": 0, "sog": 1, "toi_seconds": None}]
    out = SkaterSeasons(rows).json("shl", {"c1": "SAIK"})
    lag = out["columns"].index("Lag")
    assert out["rows"][0][lag] == {"text": "SKE", "href": "/shl/team/SAIK?season=2024%2F2025"} and out["rows"][1][lag] == "XXX"


def test_every_league_has_a_menu_label_and_its_own_stages():
    from models import SWE_LEAGUES
    assert LEAGUE_LABELS["shl"] == "SHL" and LEAGUE_LABELS["hockeyallsvenskan"] == "HockeyAllsvenskan" and set(LEAGUE_LABELS) == {"shl", "sdhl"} | set(SWE_LEAGUES)
    assert league_stages("shl") == ["regular", "playoffs"]
    assert league_stages("hockeyallsvenskan") == ["regular", "playoffs", "final", "direktkval", "direktkval_playoff", "playout", "qualification"]
    assert league_stages("hockeyettan") == ["regular", "playoffs", "playout"]  # the second regular group is part of the regular season, not a stage of its own
    assert all(s in STAGE_LABELS for k in LEAGUE_LABELS for s in league_stages(k)) and STAGE_LABELS["regular"] == "Regular season"


def test_leader_pages_describe_a_swehockey_only_league_from_its_own_data():
    from models import SWE_LEAGUES
    assert LeaderSpec("players", False).title("ndhl_norra", "regular") == "Top players, all time (by TP): NDHL Norra"
    cap = LeaderSpec("players", True).caption("hockeyallsvenskan", "regular", "2026/2027")
    assert "no time-on-ice" in cap and "stats.swehockey.se" in cap
    assert "start in 2021/22 (stats.swehockey.se)" in LeaderSpec("goalies", False).caption("ndhl_sodra", "regular", None)
    assert "over 40% of their team's game time" in LeaderSpec("goalies", True).caption("u19_norra", "regular", "2026/2027")
    for key in SWE_LEAGUES:  # every league has all three texts, so no page raises a KeyError
        LeaderSpec("goalies", False).caption(key, "playoffs", None)



def test_series_tree_lists_each_seasons_menu_with_kinds_links_and_what_is_read():
    rows = [{"season": "2024/2025", "series_id": 15986, "name": "HockeyAllsvenskan"}, {"season": "2024/2025", "series_id": 17571, "name": "Slutspel HockeyAllsvenskan"},
            {"season": "2023/2024", "series_id": 14678, "name": "HockeyAllsvenskan"}]
    tree = SeriesTree(rows, {15986: "regular season", 17571: "playoffs"}).json()
    assert [t["season"] for t in tree] == ["2024/2025", "2023/2024"]
    assert tree[0]["series"][1] == {"name": "Slutspel HockeyAllsvenskan", "url": "https://stats.swehockey.se/ScheduleAndResults/Overview/17571",
                                    "kind": "Playoffs", "read": "playoffs"}
    assert tree[1]["series"][0]["read"] is None and SeriesTree([], {}).json() == []


def test_a_series_read_as_a_stage_has_its_own_leader_title_and_caption():
    assert LeaderSpec("players", False).title("hockeyallsvenskan", "final") == "Top players, all time (by TP): HockeyAllsvenskan, final"
    assert "Play out career totals" in LeaderSpec("players", False).caption("hockeyallsvenskan", "playout", None)


def test_a_season_page_with_groups_ranks_each_group_and_names_it():
    rows = [{"rank": 1, "team_id": "a", "team_name": "A", "grp": "Södra", "gp": 1, "w": 1, "otw": 0, "l": 0, "otl": 0, "gf": 2, "ga": 1, "pts": 3},
            {"rank": 1, "team_id": "b", "team_name": "B", "grp": "Norra", "gp": 1, "w": 1, "otw": 0, "l": 0, "otl": 0, "gf": 2, "ga": 1, "pts": 3}]
    out = SeasonView("hockeyettan", "2025/2026", rows, None).standings()
    assert out["columns"][1] == "Group" and [r[1] for r in out["rows"]] == ["Norra", "Södra"]  # groups in name order, each with its own ranks
    plain = SeasonView("shl", "2025/2026", [{**rows[0], "grp": ""}], None).standings()
    assert "Group" not in plain["columns"]


def test_group_tables_gives_each_group_its_own_titled_table_and_cup_sections_put_playoffs_first_latest_round_on_top():
    row = lambda team, grp, rank: {"rank": rank, "team_id": team, "team_name": team, "grp": grp, "gp": 1, "w": 1, "otw": 0, "l": 0, "otl": 0, "gf": 2, "ga": 1, "pts": 3}
    view = SeasonView("hockeyettan", "2026/2027", [row("B", "Södra", 1), row("A", "Norra", 1), row("C", "Norra", 2)], None)
    tables = view.group_tables("Hockeyettan")
    assert [t for t, _ in tables] == ["Hockeyettan Norra", "Hockeyettan Södra"] and "Group" not in tables[0][1]["columns"]
    assert [r[0] for r in tables[0][1]["rows"]] == [1, 2]
    assert SeasonView("shl", "2026/2027", [row("A", "", 1)], None).group_tables("SHL")[0][0] == "SHL"
    cup = lambda sid, series, rnd, tie: {"series_id": sid, "series": series, "round": rnd, "tie": tie, "home": "A", "away": "B", "score": ""}
    rows = [cup(2, "Play Out Hockeyettan", "Finals", "PO 1"), cup(1, "Slutspel Hockeyettan", "Quarterfinals", "QF1"),
            cup(1, "Slutspel Hockeyettan", "Quarterfinals", "QF2"), cup(1, "Slutspel Hockeyettan", "Finals", "F1")]
    out = cup_sections(rows)
    assert [s["title"] for s in out] == ["Slutspel Hockeyettan", "Play Out Hockeyettan"]
    assert [(r["name"], [t["tie"] for t in r["ties"]]) for r in out[0]["rounds"]] == [("Finals", ["F1"]), ("Quarterfinals", ["QF1", "QF2"])]
    assert out[0]["rounds"][0]["ties"][0] == {"tie": "F1", "home": "A", "away": "B", "score": ""}


def test_a_standings_team_cell_carries_the_clubs_logo_or_its_colour_when_it_has_no_logo():
    row = lambda team, rank: {"rank": rank, "team_id": team, "team_name": team, "grp": "", "gp": 1, "w": 1, "otw": 0, "l": 0, "otl": 0, "gf": 2, "ga": 1, "pts": 3}
    assets = {"A": TeamAsset("#112233", "/logo/A")}
    view = SeasonView("shl", "2025/2026", [row("A", 1), row("swe:B", 2)], None, assets)
    cells = [r[1] for r in view.standings()["rows"]]
    assert cells[0] == {"text": "A", "href": "/shl/team/A", "logo": "/logo/A", "colour": "#112233", "zone": "final"}
    assert cells[1]["logo"] is None and cells[1]["colour"] == TeamAsset.fallback("swe:B").colour and cells[1]["href"] == "/shl/team/swe%3AB"
    assert view.group_tables("SHL")[0][1]["rows"][0][1]["logo"] == "/logo/A"  # the landing page's tables too


def test_a_standings_club_carries_the_zone_of_its_place_in_its_season():
    row = lambda team, rank: {"rank": rank, "team_id": team, "team_name": team, "grp": "", "gp": 1, "w": 1, "otw": 0, "l": 0, "otl": 0, "gf": 2, "ga": 1, "pts": 3}
    rows = [row(f"T{i}", i) for i in range(1, 15)]
    cells = [r[1] for r in SeasonView("shl", "2025/2026", rows, None).standings()["rows"]]
    assert [c.get("zone") for c in cells] == ["final"] * 6 + ["qualify"] * 4 + [None, None] + ["playout"] * 2
    assert "zone" not in SeasonView("shl", "2024/2025", rows, None).standings()["rows"][0][1]


def test_a_merged_league_marks_each_group_on_its_own_ranks():
    row = lambda team, rank, grp: {"rank": rank, "team_id": team, "team_name": team, "grp": grp, "gp": 1, "w": 1, "otw": 0, "l": 0, "otl": 0, "gf": 2, "ga": 1, "pts": 3}
    rows = [row(f"{g}{i}", i, g) for g in ("Norra", "Södra") for i in range(1, 21)]
    cells = [r[2] for r in SeasonView("hockeyettan", "2025/2026", rows, None).standings()["rows"]]
    one = ["final"] * 6 + ["qualify"] * 4 + [None] * 8 + ["playout"] * 2
    assert [c.get("zone") for c in cells] == one * 2


def test_club_gold_and_finals_are_counted_from_our_results_not_the_sites_text():
    honours = Honours(("2022/2023", "2014/2015"), ("2022/2023", "2021/2022", "2014/2015"))
    facts = dict(TeamView("shl", "VLH", "u", [], [], honours, {}, club={**CLUB_ROW, "titles": "3 st (2015)", "finals": "garbage"}).club()["facts"])
    assert facts["SM gold"] == "2 st (2015, 2023)" and facts["Finals"] == "3 st (2015, 2022, 2023)"


def test_a_club_without_a_page_still_gets_its_honours_and_one_without_either_gets_no_section():
    club = TeamView("hockeyallsvenskan", "swe:Södertälje SK", "swe:Södertälje SK", [], [], Honours(("1984/1985",), ("1984/1985", "1985/1986")), {}).club()
    assert club == {"facts": [["SM gold", "1 st (1985)"], ["Finals", "2 st (1985, 1986)"]], "links": []}
    assert TeamView("hockeyallsvenskan", "x", "x", [], [], Honours(), {}).club() is None
