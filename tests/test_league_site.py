import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import pytest
import requests

from fakes import FakeHttp, Resp
from league_site import LeagueSite, parse_seasons
from models import LEAGUES, Game, GoalieGame, PlayerProfile, SeasonIds, Skater, SkaterGame, Standing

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
    assert shl.standings("ssgt") == [Standing("LHC", "3", 1, 1, 1, 0, 0, 0, 3, 1, 3, None, "u")]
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


def test_game_records_join_each_game_to_its_stats_row():
    g = lambda i, played: {"id": i, "uuid": f"g{i}", "played": played, "homeTeamName": "A", "awayTeamName": "B", "homeTeamResult": 1, "awayTeamResult": 0,
                           "homeTeamUuid": "ha", "awayTeamUuid": "hb"}
    st = lambda i: {"DateTime": "2026-01-0%d" % i, "GameScore": {"decidedIn": "SO"}, "Venue": "V", "Attendance": 10, "info": {"gameId": i}}
    http = FakeHttp(Resp([{"games": {"x": g(1, True), "y": g(2, False)}, "stats": [st(1), st(2)]}]))
    recs = LeagueSite(LEAGUES["shl"], http).game_records("s")
    assert [r.game_uuid for r in recs] == ["g1"] and recs[0].played_on == "2026-01-01" and recs[0].decided_in == "so" and recs[0].home_uuid == "ha"
    assert http.calls[0][1]["params"]["state"] == "closed"


PROFILE = {"uuid": "u", "fullName": "Ann", "positionCode": "CE", "media": {"url": "https://cdn/x.png", "srcset": ""}}


def test_profile_and_missing_profile():
    http = FakeHttp(Resp(PROFILE), Resp(status=404))
    site = LeagueSite(LEAGUES["shl"], http)
    assert site.profile("u") == PlayerProfile("u", "Ann", position="CE", photo_url="https://cdn/x.png")
    assert http.calls[0][0].endswith("/athlete/profile-page") and http.calls[0][1]["params"] == {"athleteUuid": "u", "playerUuid": "u", "provider": "statnet"}
    assert site.profile("gone") is None


def _row(**extra):
    return {"Date": "2026-12-05", "Series": [{"language": "en", "translation": "Regular season"}], "HomeTeam": "A", "GuestTeam": "B", **extra}


SKATER_COLS = [{"name": n} for n in ("Date", "Series", "HomeTeam", "GuestTeam", "G", "A", "TP", "PlusMinus", "PIM", "PPG", "SHG", "GWG", "SOG", "HITS", "TOI")]
SKATER_ROW = _row(G=1, A=0, TP=1, PlusMinus=0, PIM=2, PPG=0, SHG=0, GWG=0, SOG=3, HITS=1, TOI="10:00")


def test_game_log_of_a_skater_and_of_a_goalie_and_of_nothing():
    goalie_cols = [{"name": n} for n in ("Date", "GP", "GPI", "GS")]
    goalie_row = _row(GP=1, GPI=1, GS=1, W=1, T=0, L=0, SO=0, GA=1, GAA="1.00", SOGA=20, SVS=19, SVSPerc="95.00")
    http = FakeHttp(Resp([{"dataColumns": SKATER_COLS, "stats": [SKATER_ROW]}]), Resp([{"dataColumns": goalie_cols, "stats": [goalie_row]}]),
                    Resp([{"dataColumns": [], "totalCount": 0}]), Resp([]))
    site = LeagueSite(LEAGUES["shl"], http)
    assert site.game_log("u", "2025/2026") == [SkaterGame.from_log("u", SKATER_ROW)]
    assert site.game_log("g", "2025/2026") == [GoalieGame.from_log("g", goalie_row)]
    assert site.game_log("n", "2025/2026") == [] and site.game_log("m", "2025/2026") == []
    assert http.calls[0][1]["params"] == {"athleteUuid": "u", "playerUuid": "u", "provider": "statnet", "season": "2025"}


def test_team_seasons_merge_the_six_team_tables_of_a_season_by_club():
    def table(*rows):
        return Resp([{"stats": [dict(r, info={"uuid": u}) for u, r in rows]}])
    http = FakeHttp(table(("a", {"G": 77, "GPG": "3.50"}), ("b", {"G": 50})), table(("a", {"SOG": 704})), table(("b", {"SVSPerc": "90.11"})),
                    table(("a", {"PPPerc": "27.85"})), table(), table(("a", {"FOPerc": "52.36"})))
    teams = {t.team_uuid: t for t in LeagueSite(LEAGUES["sdhl"], http).team_seasons("2025/2026", "n5mqrxbg0g", "closed")}
    assert (teams["a"].gf, teams["a"].sog, teams["a"].pp_pct, teams["a"].fo_pct, teams["a"].gpg) == (77, 704, 2785, 5236, 350)  # hundredths
    assert (teams["b"].gf, teams["b"].svs_pct, teams["b"].sog) == (50, 9011, None)
    assert [c[0].rsplit("/", 1)[1] for c in http.calls] == list(LeagueSite.TEAM_TABLES)
    assert http.calls[1][1]["params"]["moduleType"] == "shotsForward" and http.calls[1][1]["params"]["ssgtUuid"] == "n5mqrxbg0g"


def test_club_reads_the_club_page_of_the_league_site():
    http = FakeHttp(Resp({"uuid": "4b32-ebbfwH5fA", "ownerInstanceId": "sde1_sde", "publicUrl": "https://sde.se/", "arenaName": "Sundsvall Arena",
                          "names": {"short": "SDE"}, "info": {"founded": "1999"}}))
    c = LeagueSite(LEAGUES["sdhl"], http).club("4b32-ebbfwH5fA")
    assert (c.team_uuid, c.founded, c.arena, c.owner_instance_id) == ("4b32-ebbfwH5fA", "1999", "Sundsvall Arena", "sde1_sde")
    assert http.calls[0][0] == "https://www.sdhl.se/api/sports-v2/teams/4b32-ebbfwH5fA"


def test_club_games_reads_upcoming_and_played_games_with_score_and_state():
    team = lambda uuid, name, score: {"uuid": uuid, "names": {"short": name}, "score": score}
    game = lambda uuid, state, hs, aws, **kw: {"uuid": uuid, "startDateTime": "2026-12-26T17:00:00.000Z", "state": state, "overtime": False, "shootout": False,
                                                "venueInfo": {"name": "Arena"}, "homeTeamInfo": team("ua", "Alpha", hs), "awayTeamInfo": team("ub", "Beta", aws), **kw}
    http = FakeHttp(Resp({"upcomingGames": [game("g1", "pre-game", "N/A", "N/A"), game("g2", "period-2", "1", "0")]}),
                    Resp({"playedGames": [game("g3", "post-game", "4", "3", overtime=True)]}))
    games = LeagueSite(LEAGUES["shl"], http).club_games("ua")
    assert (games["g1"].state, games["g1"].home_goals) == ("scheduled", None)
    assert (games["g2"].state, games["g2"].home_goals, games["g2"].away_goals) == ("live", 1, 0)
    assert (games["g3"].state, games["g3"].decided_in, games["g3"].home_uuid, games["g3"].venue) == ("final", "ot", "ua", "Arena")


def test_club_games_start_in_swedish_time_winter_and_summer_and_across_midnight():
    """startDateTime is UTC: 18:00Z is 19:00 in winter (CET), 20:00 in summer (CEST); 23:30Z is already the next day in Sweden."""
    team = lambda uuid: {"uuid": uuid, "names": {"short": uuid}, "score": "N/A"}
    at = lambda uuid, when: {"uuid": uuid, "startDateTime": when, "state": "pre-game", "homeTeamInfo": team("a"), "awayTeamInfo": team("b")}
    http = FakeHttp(Resp({"upcomingGames": [at("winter", "2026-12-22T18:00:00.000Z"), at("summer", "2027-07-10T18:00:00.000Z"), at("late", "2026-12-22T23:30:00.000Z"),
                                            at("before", "2027-03-27T23:30:00.000Z"), at("still winter", "2027-03-28T00:30:00.000Z"), at("after", "2027-03-28T01:30:00.000Z")]}), Resp({}))
    games = LeagueSite(LEAGUES["shl"], http).club_games("a")
    assert [(k, g.played_on, g.starts) for k, g in games.items()] == [
        ("winter", "2026-12-22", "19:00"), ("summer", "2027-07-10", "20:00"), ("late", "2026-12-23", "00:30"),
        ("before", "2027-03-28", "00:30"), ("still winter", "2027-03-28", "01:30"), ("after", "2027-03-28", "03:30")]  # clocks go forward at 01:00Z on 28 March 2027


def test_summary_rows_carry_the_athlete_id_asked_per_club_when_a_name_is_shared():
    """Old seasons have no uuid but the response lists every athlete under a numeric id; a name that two athletes share is
    told apart by asking for each club on its own."""
    row = lambda name, team: {"GP": 1, "info": {"fullName": name, "team": {"uuid": team}}}
    ath = lambda i, first, last: (str(i), {"id": i, "firstName": first, "lastName": last})
    season = {"stats": [row("Ann Ek", "tA"), row("Stefan Nilsson", "tA"), row("Stefan Nilsson", "tB")],
              "players": dict([ath(7, "Ann", "Ek"), ath(20, "Stefan", "Nilsson"), ath(30, "Stefan", "Nilsson")])}
    club = lambda i, team: {"stats": [row("Stefan Nilsson", team)], "players": dict([ath(i, "Stefan", "Nilsson")])}
    http = FakeHttp(Resp([season]), Resp([club(20, "tA")]), Resp([club(30, "tB")]))
    rows = LeagueSite(LEAGUES["shl"], http).athlete_summary("players_summary", "ssgt", "closed")
    assert [r["info"].get("athleteId") for r in rows] == ["7", "20", "30"]
    assert [c[1]["params"].get("teamUuid") for c in http.calls] == [None, "tA", "tB"]


def test_summary_athlete_id_uses_the_position_when_a_club_has_two_of_a_name():
    """shl.se 1990/91: a forward and a goalie both called Magnus Lindberg at SSK."""
    row = lambda pos: {"GP": 1, "info": {"fullName": "Magnus Lindberg", "position": pos, "team": {"uuid": "t"}}}
    ath = lambda i, pos: (str(i), {"id": i, "firstName": "Magnus", "lastName": "Lindberg", "position": pos})
    data = {"stats": [row("F"), row("Gk")], "players": dict([ath(1, "Gk"), ath(2, "F")])}
    http = FakeHttp(Resp([data]), Resp([data]))
    rows = LeagueSite(LEAGUES["shl"], http).athlete_summary("players_summary", "ssgt", "closed")
    assert [r["info"]["athleteId"] for r in rows] == ["2", "1"]
