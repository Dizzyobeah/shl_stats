import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from counts import TeamAsset
from db import Store
from fakes import FakeConn
from models import CupTie, GameRecord, Goalie, PlayerProfile, SeasonIds, Skater, SkaterGame, Standing, TeamSeason


def test_replace_stats_deletes_then_inserts_each_row_in_one_transaction():
    conn = FakeConn()
    Store(conn).replace_stats(Skater, "shl", "2025/2026", "playoffs", [Skater("Ann", "AAA", gp=1), Skater("Bob", "BBB")])
    delete, *inserts = conn.sql
    assert delete == ("DELETE FROM player_stat WHERE league = %s AND season = %s AND stage = %s", ("shl", "2025/2026", "playoffs"))
    assert len(inserts) == 2 and inserts[0][0].startswith("INSERT INTO player_stat (league, season, stage, player_name, team_code,")
    assert inserts[0][1][:5] == ("shl", "2025/2026", "playoffs", "Ann", "AAA")


def test_replace_stats_with_no_rows_still_clears_that_kinds_table():
    conn = FakeConn()
    Store(conn).replace_stats(Goalie, "shl", "s", "regular", [])
    assert [q[0].split(" WHERE")[0] for q in conn.sql] == ["DELETE FROM goalie_stat"]


def test_insert_stats_keeps_existing_rows():
    conn = FakeConn()
    Store(conn).insert_stats("sdhl", "s", "regular", [Goalie("G", "X", mip_seconds=60)])
    assert len(conn.sql) == 1 and conn.sql[0][0].startswith("INSERT INTO goalie_stat")


def test_stat_count_of_a_table_or_column():
    conn = FakeConn({"count(": [{"n": 7}]})
    store = Store(conn)
    assert store.stat_count(Skater, "shl", "s", "regular") == 7
    store.stat_count(Goalie, "shl", "s", "regular", "mip_seconds")
    assert conn.sql[0][0] == "SELECT count(*) AS n FROM player_stat WHERE league = %s AND season = %s AND stage = %s"
    assert conn.sql[1][0].startswith("SELECT count(mip_seconds) AS n FROM goalie_stat")


def test_save_standings_upserts_team_and_standing():
    conn = FakeConn()
    Store(conn).save_standings("shl", "2025/2026", [Standing("LHC", "3", 1, 52, 30, 2, 10, 4, 150, 100, 98, "http://logo", "uuid-3")])
    team, standing = conn.sql
    assert team[1] == ("3", "http://logo", "uuid-3") and "INSERT INTO team" in team[0] and "team_uuid" in team[0]
    assert standing[1] == ("shl", "2025/2026", "3", "LHC", 1, 52, 30, 2, 10, 4, 150, 100, 98, "")  # no group


def test_add_season_stores_all_ids():
    conn = FakeConn()
    Store(conn).add_season("sdhl", SeasonIds("2016/2017", "r", "closed", "p", "closed"))
    assert conn.sql[0][1] == {"league": "sdhl", "name": "2016/2017", "ssgt": "r", "state": "closed", "playoff_ssgt": "p", "playoff_state": "closed"}


def test_league_teams_and_assets_shape_rows():
    conn = FakeConn({"DISTINCT ON": [{"team_id": "1", "team_name": "A"}], "FROM team": [{"team_id": "1", "colour": "#111", "has_logo": False}]})
    store = Store(conn)
    assert store.league_teams("shl") == {"1": "A"}
    assert store.team_assets() == {"1": TeamAsset("#111", None)}
    assert "logo IS NOT NULL" in conn.sql[-1][0] and "logo," not in conn.sql[-1][0]  # the bytes stay in the database until /logo asks


def test_logo_returns_the_bytes_and_type_of_one_team_or_none():
    conn = FakeConn({"logo_mime FROM team": [{"logo": b"<svg/>", "logo_mime": "image/svg+xml"}]})
    assert Store(conn).logo("SAIK") == (b"<svg/>", "image/svg+xml") and conn.sql[-1][1] == ("SAIK",)
    assert Store(FakeConn()).logo("none") is None


def test_teams_missing_uuid_names_the_season_to_refetch_of_one_league():
    conn = FakeConn({"team_uuid IS NULL": [{"league": "shl", "season": "2025/2026", "ssgt": "x"}]})
    assert Store(conn).teams_missing_uuid("shl") == [{"league": "shl", "season": "2025/2026", "ssgt": "x"}]
    assert conn.sql[0][1] == ("shl",) and "s.league = %s" in conn.sql[0][0]


def test_logo_and_champion_queries_take_one_league():
    conn = FakeConn()
    store = Store(conn)
    store.logos_missing("sdhl"); store.seasons_without_champion("sdhl"); store.swe_teams_without_logo("hockeyallsvenskan")
    assert [p for _, p in conn.sql] == [("sdhl",), ("sdhl",), ("hockeyallsvenskan",)]


def test_team_uuid_map():
    assert Store(FakeConn({"team_uuid IS NOT NULL": [{"team_uuid": "u1", "team_id": "FBK"}]})).team_ids_by_uuid() == {"u1": "FBK"}


def test_replace_games_keeps_the_stage_key():
    conn = FakeConn()
    Store(conn).replace_stats(GameRecord, "shl", "2025/2026", "regular", [GameRecord("g1", "2026-01-01", home_id="A")])
    assert conn.sql[0][0].startswith("DELETE FROM game ") and conn.sql[1][1][:5] == ("shl", "2025/2026", "regular", "g1", "2026-01-01")


def test_save_profile_upserts_one_row_per_player_and_league():
    conn = FakeConn()
    Store(conn).save_profile("shl", PlayerProfile("u", "Ann", photo_url="http://p"))
    sql, params = conn.sql[0]
    assert "INSERT INTO player" in sql and "ON CONFLICT (league, player_uuid) DO UPDATE" in sql and params[:3] == ("shl", "u", "Ann") and params[-1] == "http://p"


def test_players_missing_a_profile_are_the_stat_uuids_not_yet_stored():
    conn = FakeConn({"NOT IN (SELECT player_uuid FROM player": [{"player_uuid": "a"}, {"player_uuid": "b"}]})
    assert Store(conn).missing_profile_ids("sdhl") == ["a", "b"]
    assert conn.sql[0][1] == ("sdhl", "sdhl")


def test_replace_game_log_clears_both_kinds_then_inserts_and_marks_the_player_done():
    conn = FakeConn()
    Store(conn).replace_game_log("shl", "2025/2026", "u", [SkaterGame("u", "2026-01-01", "A", "B", "regular", "Regular season", g=1)])
    sqls = [q[0] for q in conn.sql]
    assert sqls[0].startswith("DELETE FROM skater_game") and sqls[1].startswith("DELETE FROM goalie_game")
    assert sqls[2].startswith("INSERT INTO skater_game (league, season, player_uuid") and conn.sql[2][1][:3] == ("shl", "2025/2026", "u")
    assert "INSERT INTO game_log_done" in sqls[3] and conn.sql[3][1] == ("shl", "2025/2026", "u")


def test_players_to_log_skips_those_done_unless_the_season_is_active():
    conn = FakeConn({"UNION": [{"player_uuid": "a"}]})
    store = Store(conn)
    assert store.players_to_log("shl", "2024/2025", refetch=False) == ["a"] and "game_log_done" in conn.sql[0][0]
    store.players_to_log("shl", "2026/2027", refetch=True)
    assert "game_log_done" not in conn.sql[1][0]


def test_player_page_reads():
    conn = FakeConn({"photo_url IS NOT NULL": [{"player_uuid": "u", "photo_url": "p"}], "FROM player WHERE": [{"player_uuid": "u", "full_name": "Ann"}],
                     "FROM skater_game": [{"played_on": "d"}], "FROM player_stat": [{"season": "s"}]})
    store = Store(conn)
    assert store.player("shl", "u")["full_name"] == "Ann" and store.player("shl", "u") is not None
    assert store.photos("shl") == {"u": "p"}
    assert store.season_lines(Skater, "shl", "u") == [{"season": "s"}]
    assert "player_name IN (SELECT player_name FROM player_stat WHERE league = %s AND player_uuid = %s)" in conn.sql[-1][0]
    assert store.game_log_rows(SkaterGame, "shl", "u") == [{"played_on": "d"}]


def test_team_games_become_game_records():
    row = {"game_uuid": "g", "played_on": __import__("datetime").date(2026, 1, 1), "home_id": "A", "away_id": "B", "home_name": None, "away_name": None,
           "home_goals": 1, "away_goals": 0, "decided_in": None, "venue": "V", "attendance": 5}
    games = Store(FakeConn({"FROM game": [row]})).team_games("shl", "2025/2026", "A")
    assert games == [GameRecord("g", "2026-01-01", "A", "B", None, None, 1, 0, None, "V", 5)]
    assert Store(FakeConn({"DISTINCT season FROM game": [{"season": "2025/2026"}]})).game_seasons("shl") == ["2025/2026"]


def test_loaded_markers_are_keyed_by_league_season_stage_and_step():
    conn = FakeConn({"FROM loaded": [{"x": 1}]})
    store = Store(conn)
    assert store.is_loaded("shl", "2000/2001", "regular", "stats") is True
    store.mark_loaded("shl", "2000/2001", "regular", "stats")
    sql, params = conn.sql[-1]
    assert sql.startswith("INSERT INTO loaded") and "ON CONFLICT DO NOTHING" in sql and params == ("shl", "2000/2001", "regular", "stats")


def test_empty_database_has_no_standings():
    assert Store(FakeConn({"NOT EXISTS (SELECT 1 FROM standing)": [{"e": True}]})).is_empty() is True
    assert Store(FakeConn({"NOT EXISTS (SELECT 1 FROM standing)": [{"e": False}]})).is_empty() is False


def test_import_state_round_trip():
    conn = FakeConn({"FROM import_state": [{"at": "t"}]})
    store = Store(conn)
    assert store.get_state("last_refresh") == "t"
    store.set_state("last_refresh")
    sql, params = conn.sql[-1]
    assert "INSERT INTO import_state" in sql and "ON CONFLICT (key) DO UPDATE" in sql and params == ("last_refresh",)


def test_team_seasons_are_loaded_when_the_season_has_rows_and_replaced_as_a_whole():
    assert Store(FakeConn({"FROM team_stat": [{"x": 1}]})).team_stats_loaded("shl", "2000/2001") is True
    conn = FakeConn()
    Store(conn).replace_team_seasons("shl", "2000/2001", [TeamSeason("2000/2001", "u", gf=5), TeamSeason("2000/2001", "v")])
    assert conn.sql[0][0].startswith("DELETE FROM team_stat") and conn.sql[0][1] == ("shl", "2000/2001")
    assert [sql[:42] for sql, _ in conn.sql[1:]] == ["INSERT INTO team_stat (league, season, tea"] * 2


def test_team_history_lists_seasons_newest_first():
    conn = FakeConn({"FROM team_stat": [{"season": "2025/2026"}], "FROM standing": [{"season": "2025/2026", "rank": 1}]})
    store = Store(conn)
    assert store.team_seasons("shl", "u") == [{"season": "2025/2026"}] and "ORDER BY season DESC" in conn.sql[0][0]
    assert store.team_standings("shl", "AAA") == [{"season": "2025/2026", "rank": 1}] and "ORDER BY season DESC" in conn.sql[1][0]

def test_rosters_are_every_season_of_a_club_in_two_queries():
    conn = FakeConn({"FROM player_stat": [{"season": "2025/2026", "player_name": "Ann"}, {"season": "2024/2025", "player_name": "Bob"}],
                     "FROM goalie_stat": [{"season": "2025/2026", "player_name": "Gus"}]})
    out = Store(conn).rosters("shl", "c1")
    assert out == {"2025/2026": ([{"season": "2025/2026", "player_name": "Ann"}], [{"season": "2025/2026", "player_name": "Gus"}]),
                   "2024/2025": ([{"season": "2024/2025", "player_name": "Bob"}], [])}
    assert len(conn.sql) == 2 and all(p == ("shl", "c1") for _, p in conn.sql) and all("stage = 'regular'" in s for s, _ in conn.sql)


def test_save_cup_replaces_a_series_tree_and_cup_rows_name_each_series():
    conn = FakeConn({"FROM swe_cup": [{"series_id": 7, "series": "Slutspel", "round": "Finals", "tie": "F1", "home": "A", "away": "B", "score": ""}]})
    store = Store(conn)
    store.save_cup("hockeyettan", "2026/2027", 7, [CupTie("Finals", "F1", "A", "B", "")])
    assert "DELETE FROM swe_cup" in conn.sql[0][0] and conn.sql[0][1] == ("hockeyettan", "2026/2027", 7)
    assert "INSERT INTO swe_cup" in conn.sql[1][0] and conn.sql[1][1] == ("hockeyettan", "2026/2027", 7, 0, "Finals", "F1", "A", "B", "")
    assert store.cup_rows("hockeyettan", "2026/2027")[0]["series"] == "Slutspel"
