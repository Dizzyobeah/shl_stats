import sys, pathlib

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import api
from counts import TeamAsset
from models import Fixture, GameRecord


class FakeStore:
    """Answers each Store method from `answers` (method name -> value; [] when not given) and records the calls."""

    def __init__(self, **answers):
        self.answers, self.calls = answers, []

    def __getattr__(self, name):
        def method(*args, **kwargs):
            self.calls.append((name, args))
            value = self.answers.get(name, [])
            return value(*args) if callable(value) else value
        return method


@pytest.fixture
def client():
    def use(**answers):
        store = FakeStore(**answers)
        api.app.dependency_overrides[api.store] = lambda: store
        api.reset_cache()
        return TestClient(api.app), store
    yield use
    api.app.dependency_overrides.clear()


SEASONS = [{"season": "2024/2025", "team_id": "A", "team_name": "Alpha", "rank": 1, "state": "closed"},
           {"season": "2025/2026", "team_id": "A", "team_name": "Alpha", "rank": 2, "state": "active"},
           {"season": "2025/2026", "team_id": "B", "team_name": "Beta", "rank": 1, "state": "active"}]


def test_health(client):
    http, _ = client()
    assert http.get("/health").json() == {"ok": True}


def test_meta_lists_every_league_with_its_menu_label_and_stages(client):
    http, _ = client()
    leagues = http.get("/meta").json()["leagues"]
    shl = leagues[0]
    assert (shl["key"], shl["label"], shl["series_menu"], shl["titles"]) == ("shl", "SHL", False, ["champions", "winners"])
    assert shl["stages"] == [{"key": "regular", "label": "Regular season"}, {"key": "playoffs", "label": "Playoffs"}]
    ha = next(lg for lg in leagues if lg["key"] == "hockeyallsvenskan")
    assert ha["series_menu"] and [s["key"] for s in ha["stages"]][-1] == "qualification" and ha["titles"] == ["winners"]
    parents = {lg["key"]: lg["parent"] for lg in leagues}
    assert parents["hockeyettan"] is None and [k for k, p in parents.items() if p == "hockeyettan"] == [
        "hockeyettan_norra", "hockeyettan_sodra", "hockeyettan_ostra", "hockeyettan_vastra"]  # the legacy groups sit under Hockeyettan


def test_the_frontends_menu_file_is_the_menu_the_api_serves():
    # web/src/generated/menu.json is written by `python api.py menu`; the Next.js build reads it (it cannot reach the API while building)
    import json
    menu = json.loads((pathlib.Path(__file__).parent.parent / "web" / "src" / "generated" / "menu.json").read_text())
    assert menu == api.menu(), "regenerate it: .venv/bin/python api.py menu > web/src/generated/menu.json"


def test_an_unknown_league_is_404(client):
    http, _ = client()
    assert http.get("/nope/race").status_code == 404


def test_race_is_the_chart_data_with_logo_routes(client):
    http, _ = client(ready=True, season_rows=SEASONS, team_assets={"A": TeamAsset("#123", "/logo/A")})
    race = http.get("/shl/race").json()
    assert race["title"] == "Elitserien/SHL, 1975/76 → now" and race["ready"] and race["seasons"] == ["2024/2025", "2025/2026"]
    assert race["teams"]["A"] == {"name": "Alpha", "counts": [1, 2], "colour": "#123", "logo": "/logo/A"} and race["teams"]["B"]["counts"] == [0, 1]


def test_a_leagues_landing_page_is_its_cup_trees_then_one_table_per_group_of_the_newest_season_with_the_source(client):
    cups = [{"series_id": 1, "series": "Slutspel Hockeyettan", "round": "Finals", "tie": "F1", "home": "A", "away": "B", "score": ""}]
    http, store = client(ready=True, active_season="2025/2026", season_standings=[STANDING | {"grp": "Södra"}, STANDING | {"grp": "Norra"}], cup_rows=cups,
                         team_assets={"SAIK": TeamAsset("#123", "/logo/SAIK")})
    out = http.get("/hockeyettan/standings").json()
    assert out["season"] == "2025/2026" and out["ready"] and out["source"] == "https://www.hockeyettan.se/tabeller/"
    assert [(s["title"], "rounds" in s) for s in out["sections"]] == [("Slutspel Hockeyettan", True), ("Hockeyettan Norra", False), ("Hockeyettan Södra", False)]
    assert out["sections"][1]["table"]["rows"][0][1] == {"text": "Skellefteå", "href": "/hockeyettan/team/SAIK", "logo": "/logo/SAIK", "colour": "#123", "zone": "final"}
    assert ("season_standings", ("hockeyettan", "2025/2026")) in store.calls and ("cup_rows", ("hockeyettan", "2025/2026")) in store.calls
    http, _ = client(ready=True, active_season=None, newest_season="2024/2025", season_standings=[STANDING], cup_rows=[])  # no active season: the newest
    out = http.get("/shl/standings").json()
    assert out["season"] == "2024/2025" and [s["title"] for s in out["sections"]] == ["SHL"]
    http, _ = client(ready=False, active_season=None, newest_season=None)
    assert http.get("/shl/standings").json() == {"ready": False, "season": None, "sections": [], "source": "https://www.shl.se/game-stats/standings/standings?count=25"}
    sources = {k: api.STANDINGS_SOURCE[k] for k in api.LEAGUE_LABELS}  # every league has one
    assert sources["u19_sodra"].endswith("/Overview/21001") and sources["ndhl_norra"] == "https://ndhl.se/tabeller-resultat/"


def test_logo_serves_the_stored_bytes_with_their_type_or_404(client):
    http, _ = client(logo=lambda team_id: (b"<svg/>", "image/svg+xml") if team_id == "swe:AIK IF" else None)
    r = http.get("/logo/swe%3AAIK%20IF")
    assert r.status_code == 200 and r.content == b"<svg/>" and r.headers["content-type"].startswith("image/svg+xml")
    assert "max-age" in r.headers["cache-control"]
    assert http.get("/logo/none").status_code == 404


def test_titles_count_champions_or_table_winners_and_say_which_kinds_a_league_has(client):
    champions = [{**SEASONS[0], "team_id": "B", "team_name": "Beta"}]
    http, _ = client(ready=True, season_rows=SEASONS, champion_rows=champions, team_assets={})
    out = http.get("/shl/titles").json()
    assert out["kinds"] == ["champions", "winners"] and out["kind"] == "champions" and out["rows"][0]["name"] == "Beta"
    assert out["caption"].startswith("Winners of the SM final")
    winners = http.get("/shl/titles?kind=winners").json()
    assert winners["rows"][0]["name"] == "Alpha" and winners["rows"][0]["titles"] == 1  # the active season is not counted
    assert http.get("/hockeyallsvenskan/titles").json()["kinds"] == ["winners"]


ROW = {"season": "2025/2026", "player_uuid": "u1", "player_name": "Ann", "team_code": "SKE", "team_uuid": "c1", "stage": "regular",
       "gp": 10, "g": 4, "a": 6, "tp": 10, "pim": 2, "gwg": 1, "ppg": 1, "shg": 0, "sog": 30, "hits": 3, "bks": 2, "plus": 5, "minus": 2,
       "plus_minus": 3, "toi_seconds": 12000}


def test_leaders_give_the_table_title_and_caption_for_the_stage_and_season(client):
    http, store = client(ready=True, active_season="2025/2026", player_rows=[ROW], photos={"u1": "http://p/1.png"}, club_ids={"c1": "SAIK"})
    out = http.get("/shl/leaders?kind=players&stage=playoffs&current=true").json()
    assert out["title"] == "Top players, current season (by TP): SHL (Elitserien, men), playoffs" and out["season"] == "2025/2026"
    assert out["caption"].startswith("Playoff totals for 2025/2026")
    cols, row = out["table"]["columns"], out["table"]["rows"][0]
    assert row[cols.index("Spelare")] == {"text": "Ann", "href": "/shl/player/u1"} and row[cols.index("Foto")] == "http://p/1.png"
    assert ("player_rows", ("shl", "2025/2026", "playoffs")) in store.calls
    assert http.get("/shl/leaders?kind=players&stage=final").status_code == 404  # SHL has no final stage


def test_player_page_has_bio_careers_seasons_and_game_logs(client):
    profile = {"full_name": "Ann Andersson", "position": "C", "photo_url": "http://p/1.png"}
    log = [{"season": "2025/2026", "played_on": "2025-10-01", "home_team": "SKE", "away_team": "LHF", "series": "SHL", "g": 1, "a": 0, "tp": 1,
            "plus_minus": 1, "pim": 0, "sog": 3, "hits": 1, "toi_seconds": 1000}]
    http, _ = client(season_lines=lambda kind, league, uuid: [ROW] if kind.__name__ == "Skater" else [], player=profile, game_log_rows=log,
                     club_ids={"c1": "SAIK"})
    out = http.get("/shl/players/u1").json()
    assert (out["name"], out["photo"], out["goalie"], out["bio"]) == ("Ann Andersson", "http://p/1.png", False, "C")
    assert [c["stage"] for c in out["careers"]] == ["regular"] and out["careers"][0]["label"] == "Regular-season career"
    assert out["seasons"]["rows"][0][out["seasons"]["columns"].index("Lag")] == {"text": "SKE", "href": "/shl/team/SAIK?season=2025%2F2026"}
    assert out["log"][0]["season"] == "2025/2026" and out["log"][0]["table"]["rows"][0][1] == "SKE - LHF"
    http, _ = client()
    assert http.get("/shl/players/none").status_code == 404


STANDING = {"season": "2025/2026", "team_id": "SAIK", "team_name": "Skellefteå", "rank": 3, "gp": 22, "w": 13, "otw": 2, "l": 5, "otl": 2,
            "gf": 77, "ga": 61, "pts": 42}


def test_team_page_has_club_stats_titles_and_one_roster_per_season_from_one_store_call(client):
    http, store = client(league_teams={"SAIK": "Skellefteå"}, team_uuid="c1", team_standings=[STANDING], team_seasons=[], final_rows=[{"name": "2023/2024", "champion_id": "SAIK", "finalist_id": "RBK"}],
                         club_info=None, active_season="2025/2026", rosters={"2025/2026": ([ROW], []), "2024/2025": ([ROW], [])})
    out = http.get("/shl/teams/SAIK").json()
    assert (out["name"], out["titles"], out["club"], out["active_season"]) == ("Skellefteå", ["2023/2024"], {"facts": [["SM gold", "1 st (2024)"], ["Finals", "1 st (2024)"]], "links": []}, "2025/2026")
    assert out["stats"]["rows"][0][0] == "2025/2026"
    assert [r["season"] for r in out["rosters"]] == ["2025/2026", "2024/2025"] and out["rosters"][0]["goalies"] is None
    assert out["rosters"][0]["skaters"]["rows"][0][0] == {"text": "Ann", "href": "/shl/player/u1"}
    assert [c[0] for c in store.calls].count("rosters") == 1 and "roster" not in [c[0] for c in store.calls]
    assert http.get("/shl/teams/NOPE").status_code == 404


def test_swehockey_club_without_a_page_still_has_its_rosters(client):
    http, _ = client(league_teams={"swe:Leksands IF": "Leksands IF"}, team_uuid="swe:Leksands IF", team_standings=[STANDING], club_info=None,
                     rosters={"2025/2026": ([ROW], [])})
    out = http.get("/hockeyallsvenskan/teams/swe%3ALeksands%20IF").json()
    assert out["club"] is None and out["rosters"][0]["season"] == "2025/2026"


def test_season_page_has_linked_standings_the_champion_and_for_swehockey_leagues_the_series(client):
    http, _ = client(season_standings=[STANDING], season_champion=("SAIK", "Skellefteå"))
    out = http.get("/shl/season", params={"name": "2025/2026"}).json()
    assert out["champion_line"] == "SM champions: Skellefteå" and out["series"] is None
    assert out["standings"]["rows"][0][1] == {"text": "Skellefteå", "href": "/shl/team/SAIK", "logo": None, "colour": TeamAsset.fallback("SAIK").colour, "zone": "final"}
    menu = [{"season": "2025/2026", "series_id": 1, "name": "HockeyAllsvenskan"}]
    http, _ = client(season_standings=[STANDING], season_champion=None, seasons=[{"name": "2025/2026", "swe_regular": 1, "swe_playoff": None}], swe_series=menu)
    out = http.get("/hockeyallsvenskan/season", params={"name": "2025/2026"}).json()
    assert out["series"][0]["series"][0]["read"] == "regular season"
    http, _ = client()
    assert http.get("/shl/season", params={"name": "1900/1901"}).status_code == 404


def test_a_swehockey_season_page_shows_every_stage_with_stats_together_each_with_its_own_top_lists(client):
    rows = lambda league, season, stage: [ROW] if stage in ("regular", "playout") else []
    http, store = client(season_standings=[STANDING], season_champion=None, seasons=[], swe_series=[], player_rows=rows, goalie_rows=lambda *a: [],
                         photos={}, club_ids={})
    out = http.get("/hockeyallsvenskan/season", params={"name": "2025/2026"}).json()
    assert [(st["stage"], st["label"]) for st in out["stages"]] == [("regular", "Regular season"), ("playout", "Play out")]  # no playoff stats: no section
    assert out["stages"][0]["players"]["rows"][0][out["stages"][0]["players"]["columns"].index("Spelare")]["text"] == "Ann"
    assert out["stages"][0]["goalies"] is None
    assert ("player_rows", ("hockeyallsvenskan", "2025/2026", "playout")) in store.calls
    http, _ = client(season_standings=[STANDING], season_champion=None)
    assert http.get("/shl/season", params={"name": "2025/2026"}).json()["stages"] is None  # only the Swehockey-only leagues merge their stages on the season page


def test_series_menu_only_for_swehockey_leagues(client):
    menu = [{"season": "2025/2026", "series_id": 1, "name": "HockeyAllsvenskan"}, {"season": "2025/2026", "series_id": 2, "name": "Slutspel HockeyAllsvenskan"}]
    http, _ = client(seasons=[{"name": "2025/2026", "swe_regular": 1, "swe_playoff": 2}], swe_series=menu)
    out = http.get("/hockeyallsvenskan/series").json()
    assert out["title"] == "HockeyAllsvenskan: series per season" and [s["read"] for s in out["tree"][0]["series"]] == ["regular season", "playoffs"]
    assert http.get("/shl/series").status_code == 404


def test_hockeyettan_has_no_series_menu_so_its_menu_is_the_same_as_shls(client):
    http, _ = client()
    menu = {lg["key"]: lg["series_menu"] for lg in http.get("/meta").json()["leagues"]}
    assert menu["hockeyettan"] is False and menu["hockeyallsvenskan"] is True  # the series page itself is hidden by the web app (its menu flag)


def test_games_default_to_the_newest_season_and_first_team_by_name(client):
    game = GameRecord("g", "2026-01-01", "A", "B", home_goals=3, away_goals=2, decided_in="ot", venue="Arena", attendance=8000)
    http, store = client(ready=True, game_seasons=["2025/2026", "2024/2025"], league_teams={"A": "Alpha", "B": "Beta"}, team_games=[game])
    out = http.get("/shl/games").json()
    assert (out["season"], out["team"]) == ("2025/2026", "A") and out["teams"] == [{"id": "A", "name": "Alpha"}, {"id": "B", "name": "Beta"}]
    assert out["table"]["rows"][0][:4] == ["2026-01-01", "Hemma", "Beta", "3-2"]
    http.get("/shl/games", params={"season": "2024/2025", "team": "B"})
    assert ("team_games", ("shl", "2024/2025", "B")) in store.calls


def test_search_groups_hits_and_builds_the_index_once(client):
    http, store = client(search_players=[("shl", "u1", "Per-Åge Skröder")], search_teams=[("shl", "SAIK", "Skellefteå")], search_seasons=[("shl", "2019/2020")])
    out = http.get("/search", params={"q": "skroder"}).json()
    assert out == {"players": [{"label": "Per-Åge Skröder (SHL)", "url": "/shl/player/u1"}], "teams": [], "seasons": []}
    http.get("/search", params={"q": "skell"})
    assert [c[0] for c in store.calls].count("search_players") == 1  # cached between queries
    assert http.get("/search", params={"q": " "}).json() == {"players": [], "teams": [], "seasons": []}


def test_a_team_id_with_a_slash_reaches_its_page_and_logo(client):
    # Swehockey's club names are ids: 'swe:IF Troja/Ljungby' arrives as %2F, which the router decodes to a slash
    tid = "swe:IF Troja/Ljungby"
    http, _ = client(league_teams={tid: "IF Troja/Ljungby"}, team_uuid=tid, team_standings=[STANDING], club_info=None, rosters={},
                     logo=lambda team_id: (b"x", "image/png") if team_id == tid else None)
    assert http.get("/hockeyallsvenskan/teams/swe%3AIF%20Troja%2FLjungby").json()["name"] == "IF Troja/Ljungby"
    assert http.get("/logo/swe%3AIF%20Troja%2FLjungby").content == b"x"


def test_a_club_keeps_its_sm_honours_in_whatever_league_it_plays_now_but_never_borrows_from_the_other_gender(client):
    finals = {"shl": [{"name": "1984/1985", "champion_id": "SSK", "finalist_id": "DIF"}], "sdhl": [{"name": "2012/2013", "champion_id": "DIF", "finalist_id": "AIK"}]}
    teams = {"shl": {"SSK": "Södertälje", "DIF": "Djurgården"}, "sdhl": {"DIF": "Djurgården"}}
    http, _ = client(league_teams=lambda lg, season=None: teams.get(lg, {"swe:Södertälje SK": "Södertälje SK", "swe:Djurgården": "Djurgården"}),
                     team_uuid=None, final_rows=lambda lg: finals[lg])
    out = http.get("/hockeyallsvenskan/teams/swe%3ASödertälje%20SK").json()
    assert out["titles"] == ["1984/1985"] and out["club"]["facts"][0] == ["SM gold", "1 st (1985)"]
    women = http.get("/ndhl/teams/swe%3ADjurg%C3%A5rden").json()
    assert women["titles"] == ["2012/2013"]  # NDHL's Djurgården gets SDHL's final, not SHL's
    assert http.get("/u19/teams/swe%3ADjurg%C3%A5rden").json()["titles"] == []


def test_today_is_the_days_games_with_logos_the_live_score_and_whether_any_is_on(client):
    games = [Fixture("2026-01-01", "19:00", "Gamma", "Delta", "Hall"),
             Fixture("2026-01-01", "15:00", "Alpha", "Beta", "Arena", 3, 2, "live", home_id="A", away_id="B"),
             Fixture("2026-01-01", "13:00", "Eps", "Zeta", "Rink", 4, 3, "final", "ot")]
    http, store = client(fixtures_from=games, team_assets={"A": TeamAsset("#111111", "/logo/A")})
    out = http.get("/shl/today").json()
    assert out["live"] and ("fixtures_from", ("shl", api.local_now().date().isoformat())) in store.calls
    assert out["table"]["columns"] == ["Time", "Home", "Away", "Result", "Status", "Arena"]
    assert [r[0] for r in out["table"]["rows"]] == ["13:00", "15:00", "19:00"]  # by start time
    assert out["table"]["rows"][1] == ["15:00", {"text": "Alpha", "href": "/shl/team/A", "logo": "/logo/A", "colour": "#111111"},
                                       {"text": "Beta", "href": "/shl/team/B", "logo": None, "colour": out["table"]["rows"][1][2]["colour"]}, "3-2", "Live", "Arena"]
    assert out["table"]["rows"][0][3:5] == ["4-3 OT", "Final"] and out["table"]["rows"][2][3:5] == ["", ""]
    assert out["date"] == "2026-01-01"  # the day of the games the store gave
    assert out["kind"] == "upcoming"  # the games the store gave are not today's


def test_today_shows_the_next_game_day_when_today_has_none(client):
    http, _ = client(fixtures_from=[Fixture("2099-01-02", "19:00", "Alpha", "Beta")], team_assets={})
    out = http.get("/shl/today").json()
    assert (out["date"], out["kind"], out["live"]) == ("2099-01-02", "upcoming", False) and out["table"]["rows"][0][0] == "19:00"


def test_today_with_nothing_left_to_schedule_shows_the_latest_games_while_the_season_runs(client):
    game = GameRecord("g", "2026-03-01", "A", "B", "Alpha", "Beta", 3, 2, "ot", "Arena")
    http, _ = client(fixtures_from=[], seasons=[{"name": "2025/2026", "state": "active", "playoff_state": "active"}], latest_games=[game], team_assets={})
    out = http.get("/shl/today").json()
    assert (out["kind"], out["date"], out["winner"]) == ("latest", "2026-03-01", None)
    assert out["table"]["rows"][0][3:5] == ["3-2 OT", "Final"]


def test_today_is_empty_only_when_the_season_is_over_and_then_names_the_winner(client):
    over = [{"name": "2025/2026", "state": "closed", "playoff_state": "closed"}]
    http, _ = client(fixtures_from=[], seasons=over, season_champion=("S", "Skellefteå"), team_assets={})
    out = http.get("/shl/today").json()
    assert (out["kind"], out["winner"], out["decided"], out["table"]) == ("over", "Skellefteå", "playoffs", None)
    http, _ = client(fixtures_from=[], seasons=[{"name": "2025/2026", "state": "closed", "playoff_state": None}], season_champion=None,
                     season_standings=[{"team_name": "Brynäs"}], team_assets={})
    out = http.get("/hockeyallsvenskan/today").json()
    assert (out["winner"], out["decided"]) == ("Brynäs", "table")  # no recorded champion: the table leader, said to be that
