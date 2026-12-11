import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import pytest

from models import LEAGUES, Game, Goalie, SeasonCatalog, SeasonIds, Skater, Standing, mmss_to_seconds
from swehockey import SweGoalie, SweSkater


def test_league_registry_and_api_url():
    assert set(LEAGUES) == {"shl", "sdhl"}
    assert LEAGUES["shl"].api == "https://www.shl.se/api/statistics-v2"
    assert LEAGUES["sdhl"].provider == "impleo" and not LEAGUES["sdhl"].has_games and not LEAGUES["sdhl"].has_hits


def test_club_id_is_stable_per_league():
    info = {"teamId": 7, "teamInfo": {"teamUuid": "u-1"}}
    assert LEAGUES["shl"].club_id(info) == "7" and LEAGUES["sdhl"].club_id(info) == "u-1"


def test_league_is_immutable():
    with pytest.raises(Exception):
        LEAGUES["shl"].key = "x"


def test_game_named_and_margin():
    g = Game("2026-03-01", "A", "B", 3, 1)
    assert g.named and g.margin("A") == 2 and g.margin("B") == -2
    assert not Game("d", None, "B", 1, 0).named and not Game("d", "A", "A", 1, 0).named


def test_game_from_site_reads_the_games_module_keys():
    g = Game.from_site({"startDateTime": "d", "homeTeamName": "A", "awayTeamName": "B", "homeTeamResult": 2, "awayTeamResult": 5})
    assert g == Game("d", "A", "B", 2, 5)


def test_season_catalog_merges_game_types_and_falls_back_to_playoff_state():
    c = SeasonCatalog()
    c.add("2000/2001", "regular", "r1", "closed")
    c.add("2000/2001", "playoff", "p1", "closed")
    c.add("2013/2014", "playoff", "p2", "closed")     # known only from its playoffs
    c.add("1999/2000", "qualification", "q", "closed")  # neither: dropped
    assert c.seasons() == [SeasonIds("2000/2001", "r1", "closed", "p1", "closed"), SeasonIds("2013/2014", None, "closed", "p2", "closed")]


def test_standing_from_api():
    x = {"info": {"code": " LHC ", "teamId": 3, "teamInfo": {"teamUuid": "u", "teamMedia": "http://logo"}}, "Rank": 1, "GP": 52, "W": 30,
         "OTW": 2, "L": 10, "OTL": 4, "G": 150, "GA": 100, "Points": 98}
    s = Standing.from_api(LEAGUES["shl"], x)
    assert (s.team, s.team_id, s.logo, s.rank, s.pts) == ("LHC", "3", "http://logo", 1, 98)


def test_stat_columns_come_from_the_fields():
    assert Skater.columns()[:2] == ("player_name", "team_code") and "toi_seconds" in Skater.columns() and "valid_ranking" not in Skater.columns()
    assert "valid_ranking" in Goalie.columns() and Goalie.TABLE == "goalie_stat"


def test_skater_from_api_blanks_sdhl_hits_and_blocks():
    x = {"info": {"uuid": "u", "fullName": " Ann ", "team": {"code": "AAA"}}, "GP": 1, "TP": 2, "G": 1, "A": 1, "PIM": 0, "GWG": 0, "PPG": 0, "SOG": 3,
         "Hits": 5, "BkS": 6, "Plus": 1, "Minus": 0, "PlusMinus": 1, "TOI_GP": "18:58"}
    shl, sdhl = Skater.from_api(LEAGUES["shl"], x), Skater.from_api(LEAGUES["sdhl"], x)
    assert (shl.player_name, shl.hits, shl.bks, shl.toi_seconds) == ("Ann", 5, 6, 1138)
    assert (sdhl.hits, sdhl.bks) == (None, None)


def test_goalie_from_api_and_flag():
    x = {"info": {"uuid": "g", "fullName": "Gus", "teamCode": "BBB"}, "GP": 3, "GPI": 3, "SVS": 70, "GA": 10, "W": 1, "T": 0, "L": 2, "SO": 0,
         "MIP": "60:00", "ValidRanking": True}
    g = Goalie.from_api(LEAGUES["shl"], x)
    assert (g.team_code, g.mip_seconds, g.valid_ranking) == ("BBB", 3600, True)
    assert Goalie.from_api(LEAGUES["sdhl"], {**x, "ValidRanking": None}).valid_ranking is False


def test_stats_from_swehockey_use_the_site_team_code():
    sk = Skater.from_swehockey(SweSkater("Alpha HC", "Ann", gp=5, tp=3, g=1, a=2, sog=9, plus=1, plus_minus=1), "ALP")
    assert (sk.team_code, sk.player_name, sk.player_uuid, sk.hits, sk.tp) == ("ALP", "Ann", None, None, 3)
    gk = Goalie.from_swehockey(SweGoalie("Alpha HC", "Gus", gp=5, gpi=4, svs=90, ga=10, w=2, l=2, so=1, mip=7200, ranked=True), "ALP")
    assert (gk.mip_seconds, gk.valid_ranking, gk.t) == (7200, True, None)


def test_mmss_to_seconds():
    assert mmss_to_seconds("18:58") == 1138 and mmss_to_seconds(None) is None and mmss_to_seconds("x") is None
