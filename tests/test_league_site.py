import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import pytest
import requests

from fakes import FakeHttp, Resp
from league_site import LeagueSite, parse_seasons
from models import LEAGUES, Game, SeasonIds, Skater, Standing

STANDING = {"info": {"code": "LHC", "teamId": 3, "teamInfo": {"teamUuid": "u", "teamMedia": None}}, "Rank": 1, "GP": 1, "W": 1, "OTW": 0, "L": 0,
            "OTL": 0, "G": 3, "GA": 1, "Points": 3}


def test_parse_seasons():
    rec = "{state:%s,ssgtUuid:%s,gameType:{uuid:g,code:%s,deleted:d,name:n},season:{uuid:u,code:c,deleted:d,name:%s},series:{uuid:v,code:%s}}"
    html = ("<script>window.__INITIAL_STATE__=(function(a,b$,c,d,e,f,p1,p2){return [" + rec % ("a", "b$", "c", "d", "e") + ","
            + rec % ("a", "b$", "c", "d", "f") + "," + rec % ("a", "p1", "p2", "d", "e")
            + "]}(\"closed\",\"qd0-1\",\"regular\",\"2000/2001\",\"SHL\",\"Allsvenskan\",\"qd0-2\",\"playoff\"));</script>")
    assert parse_seasons(html) == [SeasonIds("2000/2001", "qd0-1", "closed", "qd0-2", "closed")]


def test_standings_parse_and_empty_season():
    shl = LeagueSite(LEAGUES["shl"], FakeHttp(Resp({"leagueStandings": [STANDING]}), Resp([])))
    assert shl.standings("ssgt") == [Standing("LHC", "3", 1, 1, 1, 0, 0, 0, 3, 1, 3, None)]
    assert shl.standings("2014") == []  # SDHL 2014/15 answers with []
    url, kw = shl.http.calls[0]
    assert url == "https://www.shl.se/api/statistics-v2/league-standings" and kw["params"] == {"ssgtUuid": "ssgt"}


def test_summary_params_and_empty_season():
    http = FakeHttp(Resp([{"stats": [{"x": 1}]}]), Resp([]))
    sdhl = LeagueSite(LEAGUES["sdhl"], http)
    assert sdhl.summary("players_summary", "s", "closed") == [{"x": 1}] and sdhl.summary("goalkeepers_summary", "s", "closed") == []
    assert http.calls[0][1]["params"] == {"ssgtUuid": "s", "moduleType": "summary", "count": 5000, "provider": "impleo", "state": "closed"}


def test_server_error_raises_http_error():
    with pytest.raises(requests.HTTPError):
        LeagueSite(LEAGUES["sdhl"], FakeHttp(Resp(status=500))).summary("players_summary", "s", "closed")


def test_skaters_are_models():
    x = {"info": {"uuid": "u", "fullName": "Ann", "team": {"code": "A"}}, "GP": 1, "TP": 1, "G": 1, "A": 0, "PIM": 0, "GWG": 0, "PPG": 0, "SOG": 1,
         "Hits": 1, "BkS": 1, "Plus": 0, "Minus": 0, "PlusMinus": 0}
    assert LeagueSite(LEAGUES["shl"], FakeHttp(Resp([{"stats": [x]}]))).skaters("s", "closed") == [Skater.from_api(LEAGUES["shl"], x)]


def test_games_keep_only_played_ones():
    g = lambda played: {"played": played, "startDateTime": "d", "homeTeamName": "A", "awayTeamName": "B", "homeTeamResult": 1, "awayTeamResult": 0}
    http = FakeHttp(Resp([{"games": {"1": g(True), "2": g(False)}}]))
    assert LeagueSite(LEAGUES["shl"], http).games("s") == [Game("d", "A", "B", 1, 0)]


def test_layout_seasons_reads_this_providers_league_series():
    e = lambda series, game, ssgt, name: {"series": {"code": series}, "gameType": {"code": game}, "season": {"name": name}, "ssgtUuid": ssgt, "state": "closed"}
    data = [{"provider": "statnet", "originalSeasonSeriesGameTypeTeams": []},
            {"provider": "impleo", "originalSeasonSeriesGameTypeTeams": [e("SDHL", "regular", "r", "2016/2017"), e("SDHL", "playoff", "p", "2016/2017"), e("Other", "regular", "x", "2016/2017")]}]
    assert LeagueSite(LEAGUES["sdhl"], FakeHttp(Resp(data))).layout_seasons() == [SeasonIds("2016/2017", "r", "closed", "p", "closed")]


def test_discover_shl_needs_the_season_in_progress_and_sdhl_uses_layout():
    with pytest.raises(ValueError):
        LeagueSite(LEAGUES["shl"], FakeHttp()).discover(None)
    data = [{"provider": "impleo", "originalSeasonSeriesGameTypeTeams": []}]
    assert LeagueSite(LEAGUES["sdhl"], FakeHttp(Resp(data))).discover(None) == []
