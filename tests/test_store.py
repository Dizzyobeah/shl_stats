import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from counts import TeamAsset
from db import Store
from fakes import FakeConn
from models import Goalie, SeasonIds, Skater, Standing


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
    Store(conn).save_standings("shl", "2025/2026", [Standing("LHC", "3", 1, 52, 30, 2, 10, 4, 150, 100, 98, "http://logo")])
    team, standing = conn.sql
    assert team[1] == ("3", "http://logo") and "INSERT INTO team" in team[0]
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
