import re
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from counts import TeamAsset
import db
from db import Store
from fakes import FakeConn
from models import ClubInfo, GameRecord, Goalie, PlayerProfile, SeasonIds, Skater, SkaterGame, Standing, TeamSeason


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
    assert standing[1] == ("shl", "2025/2026", "3", "LHC", 1, 52, 30, 2, 10, 4, 150, 100, 98)


def test_add_season_stores_all_ids():
    conn = FakeConn()
    Store(conn).add_season("sdhl", SeasonIds("2016/2017", "r", "closed", "p", "closed"))
    assert conn.sql[0][1] == {"league": "sdhl", "name": "2016/2017", "ssgt": "r", "state": "closed", "playoff_ssgt": "p", "playoff_state": "closed"}


def test_league_teams_and_assets_shape_rows():
    conn = FakeConn({"DISTINCT ON": [{"team_id": "1", "team_name": "A"}], "FROM team": [{"team_id": "1", "colour": "#111", "logo": None, "logo_mime": None}]})
    store = Store(conn)
    assert store.league_teams("shl") == {"1": "A"}
    assert store.team_assets() == {"1": TeamAsset("#111", None)}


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


def test_team_pages_read_the_roster_of_a_club_in_one_season_split_by_kind():
    conn = FakeConn({"FROM player_stat": [{"player_name": "Ann"}], "FROM goalie_stat": [{"player_name": "Gus"}]})
    skaters, goalies = Store(conn).roster("shl", "2025/2026", "50e6-50e6DYeWM")
    assert [r["player_name"] for r in skaters] == ["Ann"] and [r["player_name"] for r in goalies] == ["Gus"]
    assert all("team_uuid = %s" in sql and "stage = 'regular'" in sql for sql, _ in conn.sql)
    assert conn.sql[0][1] == ("shl", "2025/2026", "50e6-50e6DYeWM")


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


def test_roster_seasons_are_the_seasons_with_a_player_of_that_club():
    conn = FakeConn({"DISTINCT season": [{"season": "2025/2026"}, {"season": "2024/2025"}]})
    assert Store(conn).roster_seasons("shl", "u") == ["2025/2026", "2024/2025"]
    assert "WHERE league = %s AND team_uuid = %s ORDER BY season DESC" in conn.sql[0][0]


def test_search_and_season_page_reads():
    conn = FakeConn({"FROM standing WHERE league": [{"rank": 1}], "SELECT champion_id": [{"champion_id": "SAIK", "champion_name": "Skellefteå"}],
                     "DISTINCT ON (league, team_id)": [{"league": "shl", "team_id": "SAIK", "team_name": "Skellefteå"}],
                     "FROM team WHERE team_id": [{"club": "50e6-50e6DYeWM"}]})
    store = Store(conn)
    assert store.season_standings("shl", "2025/2026") == [{"rank": 1}] and "ORDER BY rank" in conn.sql[0][0]
    assert store.season_champion("shl", "2025/2026") == ("SAIK", "Skellefteå")
    assert store.search_teams() == [("shl", "SAIK", "Skellefteå")] and "ORDER BY league, team_id, season DESC" in conn.sql[2][0]
    assert store.team_uuid("SAIK") == "50e6-50e6DYeWM"
    assert store.search_players() == [] and "player_uuid IS NOT NULL" in conn.sql[-1][0]
    assert store.search_seasons() == [] and conn.sql[-1][0].startswith("SELECT league, name FROM season")


def test_seasons_a_club_won_are_its_champion_seasons_newest_first():
    conn = FakeConn({"FROM season WHERE league": [{"name": "2025/2026"}]})
    assert Store(conn).champion_seasons("shl", "SAIK") == ["2025/2026"]
    assert "champion_id = %s" in conn.sql[0][0] and "ORDER BY name DESC" in conn.sql[0][0] and conn.sql[0][1] == ("shl", "SAIK")


def test_migrations_run_once_each_in_name_order_and_are_recorded(tmp_path):
    for name, sql in (("0002_b.sql", "ALTER TABLE b"), ("0001_a.sql", "ALTER TABLE a"), ("0003_c.sql", "ALTER TABLE c")):
        (tmp_path / name).write_text(sql)
    conn = FakeConn({"FROM schema_migration": [{"name": "0001_a.sql"}]})
    assert db.migrate(conn, tmp_path) == ["0002_b.sql", "0003_c.sql"]
    run = [(sql, params) for sql, params in conn.sql if not sql.startswith("SELECT")]
    assert run == [("ALTER TABLE b", None), ("INSERT INTO schema_migration (name) VALUES (%s)", ("0002_b.sql",)),
                   ("ALTER TABLE c", None), ("INSERT INTO schema_migration (name) VALUES (%s)", ("0003_c.sql",))]


def test_shipped_migrations_are_numbered_sql_files():
    names = [p.name for p in sorted(db.MIGRATIONS.glob("*.sql"))]
    assert names and all(re.fullmatch(r"\d{4}_[a-z0-9_]+\.sql", n) for n in names)
    assert [int(n[:4]) for n in names] == list(range(1, len(names) + 1))


def test_club_keys_fall_back_to_the_team_id_for_clubs_only_swehockey_knows():
    conn = FakeConn({"COALESCE(team_uuid, team_id)": [{"team_id": "swe:Ormsta HC", "club": "swe:Ormsta HC"}]})
    store = Store(conn)
    assert store.club_keys() == {"swe:Ormsta HC": "swe:Ormsta HC"}
    store.team_uuid("swe:Ormsta HC")
    assert "COALESCE(team_uuid, team_id)" in conn.sql[-1][0]


def test_row_clubs_are_set_on_both_tables_only_where_missing():
    conn = FakeConn()
    Store(conn).set_row_club("sdhl", "2011/2012", "AIK", "f7c8")
    assert [sql.split(" SET")[0] for sql, _ in conn.sql] == ["UPDATE player_stat", "UPDATE goalie_stat"]
    assert all("team_uuid IS NULL" in sql and params == ("f7c8", "sdhl", "2011/2012", "AIK") for sql, params in conn.sql)


def test_club_info_is_saved_per_club_and_read_back_with_its_page_parts():
    conn = FakeConn({"FROM team_info": [{"team_uuid": "u", "owner_instance_id": "saik1_saik", "founded": "1921"}]})
    store = Store(conn)
    store.save_club("shl", ClubInfo("u", "saik1_saik", "1921", None, None, None, None, None, None, None, None, None))
    assert conn.sql[0][0].startswith("INSERT INTO team_info") and "ON CONFLICT (league, team_uuid) DO UPDATE" in conn.sql[0][0]
    assert store.club_info("shl", "u") == {"team_uuid": "u", "owner_instance_id": "saik1_saik", "founded": "1921"}
    assert conn.sql[-1][1] == ("shl", "u")


def test_clubs_of_a_league_are_the_uuids_of_its_standings():
    conn = FakeConn({"FROM standing s": [{"team_uuid": "u1"}]})
    assert Store(conn).club_uuids("sdhl") == ["u1"]
    assert "s.league = %s" in conn.sql[0][0] and conn.sql[0][1] == ("sdhl",)


def test_club_ids_map_a_clubs_key_to_its_team_id():
    conn = FakeConn({"COALESCE(team_uuid, team_id)": [{"club": "c1", "team_id": "SAIK"}, {"club": "swe:Ormsta HC", "team_id": "swe:Ormsta HC"}]})
    assert Store(conn).club_ids("shl") == {"c1": "SAIK", "swe:Ormsta HC": "swe:Ormsta HC"}


def test_save_swe_season_adds_a_season_or_updates_only_its_series_ids():
    conn = FakeConn()
    Store(conn).save_swe_season("ndhl_norra", "2026/2027", "active", 20958, None)
    sql, params = conn.sql[0]
    assert "INSERT INTO season" in sql and "ON CONFLICT (league, name) DO UPDATE SET swe_regular" in sql and "state = " not in sql.split("DO UPDATE")[1]
    assert params == ("ndhl_norra", "2026/2027", "active", 20958, None)


def test_a_logo_url_is_only_set_where_the_club_has_none():
    conn = FakeConn()
    Store(conn).save_logo_url("swe:Piteå HC", "u/p.png")
    assert conn.sql == [("UPDATE team SET logo_url = %s WHERE team_id = %s AND logo_url IS NULL", ("u/p.png", "swe:Piteå HC"))]


def test_save_swe_season_replaces_the_seasons_series_menu_in_order():
    conn = FakeConn()
    Store(conn).save_swe_season("hockeyallsvenskan", "2024/2025", "closed", 15986, 17571, [(15986, "HockeyAllsvenskan"), (17571, "Slutspel HockeyAllsvenskan")])
    assert conn.sql[1] == ("DELETE FROM swe_series WHERE league = %s AND season = %s", ("hockeyallsvenskan", "2024/2025"))
    assert [q[1] for q in conn.sql[2:]] == [("hockeyallsvenskan", "2024/2025", 15986, "HockeyAllsvenskan", 0),
                                            ("hockeyallsvenskan", "2024/2025", 17571, "Slutspel HockeyAllsvenskan", 1)]


def test_enqueue_queues_a_league_once_while_it_is_queued_or_running():
    conn = FakeConn()
    Store(conn).enqueue("shl")
    sql, params = conn.sql[0]
    assert sql.startswith("INSERT INTO import_job (league)") and "ON CONFLICT (league) WHERE state IN ('queued', 'running') DO NOTHING" in sql
    assert params == ("shl",)


def test_claim_job_takes_the_oldest_queued_job_without_waiting_for_others_and_reclaims_a_dead_workers_job():
    conn = FakeConn({"FOR UPDATE SKIP LOCKED": [{"id": 7, "league": "sdhl"}]})
    job = Store(conn).claim_job("worker-1")
    sql, params = conn.sql[0]
    assert job == {"id": 7, "league": "sdhl"} and params == ("worker-1",)
    assert "state = 'queued' OR (state = 'running' AND started_at < now() - interval '24 hours')" in sql  # ponytail: a dead worker's job waits a day
    assert "ORDER BY queued_at, id FOR UPDATE SKIP LOCKED LIMIT 1" in sql and "RETURNING id, league" in sql


def test_claim_job_returns_none_when_nothing_is_queued():
    assert Store(FakeConn()).claim_job("w") is None


def test_finish_job_marks_done_or_failed_with_the_error():
    conn = FakeConn()
    Store(conn).finish_job(7, None)
    Store(conn).finish_job(8, "ReadTimeout")
    assert conn.sql[0][1] == (None, None, 7) and conn.sql[1][1] == ("ReadTimeout", "ReadTimeout", 8)
    assert "CASE WHEN %s::text IS NULL THEN 'done' ELSE 'failed' END" in conn.sql[0][0]


def test_init_runs_the_schema_under_an_advisory_lock_so_instances_starting_together_do_not_race():
    import db
    conn = FakeConn()
    db.init(conn)
    assert conn.sql[0][0] == "SELECT pg_advisory_lock(%s)" and conn.sql[-1][0] == "SELECT pg_advisory_unlock(%s)"
    assert conn.sql[0][1] == conn.sql[-1][1] == (db.LOCK_KEY,)
