import sys, pathlib
from datetime import datetime, timedelta, timezone

import requests
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from importer import ChampionFinder, Importer, LiveSync, StatGaps, brand_colour, brand_colour_image, logo_colour, refresh_due, stages
from models import LEAGUES, ClubInfo, Fixture, Game, CupTie, GameRecord, PlayerProfile, Skater, SkaterGame, Standing, TeamSeason
from swehockey import SweGoalie, SweSkater, TeamCodes
from fakes import FakeHttp, Resp


def test_stat_gaps_say_what_swehockey_must_fill():
    assert not StatGaps(5, 2, 2).any
    g = StatGaps(0, 0, 0)
    assert g.any and g.needs_skaters and g.needs_goalies
    m = StatGaps(5, 2, 0)   # goalies without minutes (all of SDHL)
    assert m.any and not m.needs_skaters and not m.needs_goalies and m.needs_minutes


def test_brand_colour_picks_the_strong_mid_dark_fill_and_defaults_to_grey():
    assert brand_colour('<svg><path fill="#cc0000"/><path fill="#fff"/></svg>') == "#cc0000"
    assert brand_colour("<svg/>") == "#7a869a"


def png(*shapes, size=(80, 80)) -> bytes:
    """A transparent PNG with filled rectangles: (colour, box)."""
    import io
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    for colour, box in shapes:
        ImageDraw.Draw(img).rectangle(box, fill=colour)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def test_brand_colour_image_is_the_biggest_strong_colour_ignoring_white_black_and_the_transparent_corners():
    crest = png(((255, 255, 255, 255), (0, 0, 80, 80)), ((0, 0, 0, 255), (0, 0, 80, 8)), ((204, 0, 0, 255), (10, 10, 70, 70)), ((0, 0, 200, 255), (0, 0, 12, 12)))
    assert brand_colour_image(crest) == "#cc0000"


def test_brand_colour_image_is_grey_for_a_png_with_a_corrupt_chunk():
    # a corrupt PNG raises SyntaxError while its pixels load (not OSError/ValueError): one bad logo must not stop a league refresh
    good = png(((204, 0, 0, 255), (10, 10, 70, 70)))
    assert brand_colour_image(good[:33] + b"\x00\x00\x00\x00" + good[37:]) == "#7a869a"


def test_brand_colour_image_is_grey_for_a_logo_with_no_colour_or_no_image():
    assert brand_colour_image(png(((255, 255, 255, 255), (0, 0, 80, 80)), ((20, 20, 20, 255), (10, 10, 40, 40)))) == "#7a869a"
    assert brand_colour_image(b"not an image") == "#7a869a"


def test_logo_colour_reads_an_svg_or_an_image_and_falls_back_to_the_clubs_own_colour_instead_of_grey():
    from counts import fallback_colour
    assert logo_colour("1", b'<svg><path fill="#cc0000"/></svg>', "image/svg+xml") == "#cc0000"
    assert logo_colour("1", png(((0, 128, 0, 255), (5, 5, 60, 60))), "image/png") == "#008000"
    assert logo_colour("swe:Ormsta HC", b"<svg/>", "image/svg+xml") == fallback_colour("swe:Ormsta HC")
    assert logo_colour("swe:Ormsta HC", None, None) == fallback_colour("swe:Ormsta HC")  # no logo at all


class ColourStore:
    def __init__(self, missing=(), grey=()):
        self._missing, self._grey, self.saved = list(missing), list(grey), []

    def logos_missing(self, league):
        return self._missing

    def grey_colours(self, league):
        return self._grey

    def save_logo(self, team_id, content, mime, colour):
        self.saved.append(("logo", team_id, mime, colour))

    def save_colour(self, team_id, colour):
        self.saved.append(("colour", team_id, colour))


def test_fetch_logos_colours_a_png_club_from_its_logo():
    red = png(((204, 0, 0, 255), (5, 5, 60, 60)))
    store = ColourStore(missing=[{"team_id": "swe:AIK", "logo_url": "http://x/aik.png"}])
    Importer(store, {}, FakeSwehockey(), http=FakeHttp(Resp(content=red, text="")), pause=0).fetch_logos("hockeyallsvenskan")
    assert store.saved == [("logo", "swe:AIK", "image/png", "#cc0000")]


def test_fix_grey_colours_repairs_stored_clubs_from_their_logo_or_gives_a_logoless_one_its_own_colour():
    from counts import fallback_colour
    green = png(((0, 128, 0, 255), (5, 5, 60, 60)))
    store = ColourStore(grey=[{"team_id": "swe:A", "logo": memoryview(green), "logo_mime": "image/png"},
                            {"team_id": "swe:B", "logo": None, "logo_mime": None}])
    Importer(store, {}, FakeSwehockey(), pause=0).fix_grey_colours("hockeyallsvenskan")
    assert store.saved == [("colour", "swe:A", "#008000"), ("colour", "swe:B", fallback_colour("swe:B"))]


class FakeSwehockey:
    def __init__(self, final=None):
        self._final, self.asked = final, []

    def final(self, series):
        self.asked.append(series)
        return self._final


class FakeSite:
    def __init__(self, games):
        self._games = games

    def games(self, ssgt):
        return self._games


TEAMS = {"1": "Skellefteå", "2": "Rögle"}
SEASON = {"league": "shl", "name": "2025/2026", "playoff_ssgt": "p", "swe_playoff": 9}


def test_champion_finder_prefers_the_league_sites_games():
    swe = FakeSwehockey()
    games = [Game("1", "Skellefteå AIK", "Rögle BK", 3, 1)]
    assert ChampionFinder({"shl": FakeSite(games)}, swe).find(SEASON, TEAMS) == ("1", "2") and swe.asked == []


def test_champion_finder_falls_back_to_swehockey_when_games_name_no_club():
    swe = FakeSwehockey(("Rögle BK", "Skellefteå AIK"))
    coded = [Game("1", "SKE", "ROG", 3, 1)]  # shl.se 2017-2022 lists team codes
    assert ChampionFinder({"shl": FakeSite(coded)}, swe).find(SEASON, TEAMS) == ("2", "1") and swe.asked == [9]


def test_champion_finder_without_a_games_module_uses_swehockey_only():
    swe = FakeSwehockey(("Skellefteå AIK", "Rögle BK"))
    assert ChampionFinder({"sdhl": FakeSite([])}, swe).find({**SEASON, "league": "sdhl"}, TEAMS) == ("1", "2")
    assert ChampionFinder({"shl": FakeSite([])}, FakeSwehockey()).find({**SEASON, "swe_playoff": None, "playoff_ssgt": None}, TEAMS) is None


class FakeStore:
    """Answers the importer's questions from fields and records what it writes."""

    def __init__(self, counts=(0, 0, 0), teams=None, seasons=None):
        self.counts, self.teams, self._seasons = counts, teams or {}, seasons or []
        self.written, self.minutes, self.champions, self.marked = [], [], [], []

    def stat_count(self, kind, league, season, stage, column="*"):
        sk, gk, mip = self.counts
        return sk if kind is Skater else mip if column == "mip_seconds" else gk

    def site_names(self, *a):
        return [{"player_name": "Ann", "team_code": "ALP"}]

    def goalie_ids(self, *a):
        return [{"id": 9, "player_name": "Gus", "team_code": "ALP", "gpi": 4}]

    def insert_stats(self, league, season, stage, rows):
        self.written.append((type(rows[0]).__name__, [r.team_code for r in rows]) if rows else None)

    def set_minutes(self, rid, mip, valid):
        self.minutes.append((rid, mip, valid))

    def transaction(self):
        from contextlib import nullcontext
        return nullcontext()

    def league_teams(self, league, season=None):
        return self.teams

    def seasons_without_champion(self, league=None):
        return self._seasons

    def set_champion(self, *a):
        self.champions.append(a)

    def is_loaded(self, *a):
        return False

    def mark_loaded(self, *a):
        self.marked.append(a)

    def team_ids_by_uuid(self):
        return {}


class FakeSwe:
    def __init__(self, skaters=(), goalies=()):
        self.skaters, self.goalies = list(skaters), list(goalies)

    asked = 0

    def players(self, series):
        self.asked += 1
        return self.skaters, self.goalies


def importer(store, swe=None, sites=None):
    return Importer(store, sites or {}, swe or FakeSwe(), pause=0)


SKATERS = [SweSkater("Alpha HC", "Ann", gp=1, tp=1)]
GOALIES = [SweGoalie("Alpha HC", "Gus", gpi=4, mip=7200)]


def test_fill_inserts_what_the_league_site_lacks_with_learned_team_codes():
    store, codes = FakeStore((0, 0, 0)), TeamCodes()
    importer(store, FakeSwe(SKATERS, GOALIES)).fill_from_swehockey("shl", "2000/2001", "regular", [5], codes)
    assert store.written == [("Skater", ["ALP"]), ("Goalie", ["ALP"])]  # Ann is on the site as ALP, so is her team's code for Gus
    assert importer(FakeStore((0, 0, 0)), FakeSwe(SKATERS, GOALIES)).fill_from_swehockey("shl", "s", "regular", [5], TeamCodes()) is True
    assert store.minutes == []


def test_fill_only_sets_minutes_when_goalies_exist_without_them():
    store = FakeStore((5, 1, 0))
    importer(store, FakeSwe(SKATERS, GOALIES)).fill_from_swehockey("sdhl", "2020/2021", "regular", [5], TeamCodes({"Alpha HC": "ALP"}))
    assert store.written == [] and store.minutes == [(9, 7200, True)]


def test_fill_does_nothing_when_nothing_is_missing_or_no_series():
    swe = FakeSwe(SKATERS, GOALIES)
    importer(FakeStore((5, 2, 2)), swe).fill_from_swehockey("shl", "s", "regular", [5], TeamCodes())
    importer(FakeStore((0, 0, 0)), swe).fill_from_swehockey("shl", "s", "regular", [], TeamCodes())
    assert swe.asked == 0


def test_update_champions_stores_the_matched_club_and_skips_stopped_finals():
    seasons = [{"league": "sdhl", "name": "2019/2020", "playoff_ssgt": "p", "swe_playoff": 1},
               {"league": "sdhl", "name": "2022/2023", "playoff_ssgt": None, "swe_playoff": 7}]
    store = FakeStore(teams={"1": "Luleå/MSSK"}, seasons=seasons)
    imp = importer(store)
    imp.champions = type("F", (), {"find": lambda self, s, teams, finals=None: ("1", "2")})()
    imp.update_champions("shl")
    assert store.champions == [("sdhl", "2022/2023", "1", "Luleå/MSSK", "2")]


class GameStore(FakeStore):
    """FakeStore plus what the games, profiles and game logs ask for."""

    def __init__(self, seasons, stored=0, missing=(), to_log=(), no_uuid=()):
        super().__init__(seasons=seasons)
        self.all, self.stored, self.missing, self.to_log, self.no_uuid = seasons, stored, list(missing), list(to_log), list(no_uuid)
        self.replaced, self.profiles, self.logs, self.saved = [], [], [], []

    def seasons(self, league=None):
        return [s for s in self.all if league in (None, s["league"])]

    def team_ids_by_uuid(self):
        return {"ua": "A", "ub": "B"}

    def stat_count(self, kind, league, season, stage, column="*"):
        return self.stored

    def replace_stats(self, kind, league, season, stage, rows):
        self.replaced.append((kind, league, season, stage, rows))

    def league_teams(self, league, season=None):
        return {"A": "Alpha", "B": "Beta"}

    def missing_profile_ids(self, league):
        return self.missing

    def save_profile(self, league, p):
        self.profiles.append((league, p.player_uuid))

    def players_to_log(self, league, season, refetch):
        self.logs.append((league, season, refetch))
        return self.to_log

    def replace_game_log(self, league, season, uuid, games):
        self.saved.append((league, season, uuid, len(games)))

    def teams_missing_uuid(self, league=None):
        return self.no_uuid

    def save_standings(self, league, season, rows):
        self.no_uuid = [r for r in self.no_uuid if r["season"] != season]
        self.written.append((league, season))


class GameSite:
    def __init__(self, league, records=(), profile=None, log=()):
        self.league, self._records, self._profile, self._log = LEAGUES[league], list(records), profile, list(log)

    def game_records(self, ssgt):
        return self._records

    def profile(self, uuid):
        return self._profile

    def game_log(self, uuid, season):
        return self._log

    def standings(self, ssgt):
        return []


def season(league="shl", state="closed", **kw):
    return {"league": league, "name": "2025/2026", "ssgt": "r", "state": state, "playoff_ssgt": None, "playoff_state": None,
            "swe_regular": None, "swe_playoff": None, **kw}


def test_import_games_resolves_site_clubs_by_uuid_and_skips_stored_closed_seasons():
    rec = GameRecord("g", "2026-01-01", home_uuid="ua", away_uuid="ub", home_goals=1, away_goals=0)
    store = GameStore([season()])
    importer(store, sites={"shl": GameSite("shl", [rec])}).import_games("shl")
    kind, league, name, stage, rows = store.replaced[0]
    assert (kind, league, name, stage) == (GameRecord, "shl", "2025/2026", "regular") and (rows[0].home_id, rows[0].away_id) == ("A", "B")
    stored = GameStore([season()])
    stored.is_loaded = lambda *a: True  # the closed season's games were loaded by an earlier run
    importer(stored, sites={"shl": GameSite("shl", [rec])}).import_games("shl")
    assert stored.replaced == []
    live = GameStore([season(state="active")], stored=5)
    importer(live, sites={"shl": GameSite("shl", [rec])}).import_games("shl")
    assert len(live.replaced) == 1


def test_import_games_for_sdhl_reads_swehockeys_schedule_and_matches_names():
    class Swe:
        def schedule(self, series):
            return [GameRecord("swe:1", "2026-01-01", home_name="Alpha HC", away_name="Nobody", home_goals=2, away_goals=1)]
    store = GameStore([season("sdhl", swe_regular=7)])
    importer(store, Swe(), sites={"sdhl": GameSite("sdhl")}).import_games("sdhl")
    rows = store.replaced[0][4]
    assert (rows[0].home_id, rows[0].away_id) == ("A", None)


class FixtureStore(GameStore):
    def __init__(self, seasons, today=()):
        super().__init__(seasons)
        self.today, self.fixtures = list(today), []

    def fixtures_on(self, league, day):
        return self.today

    def fixtures_from(self, league, day):
        return self.today

    def replace_fixtures(self, league, fixtures, first, last=None):
        self.fixtures.append((league, fixtures, first, last))

    def team_uuid(self, team_id):
        return {"A": "ua", "B": "ub"}.get(team_id)


class FixtureSite(GameSite):
    def __init__(self, league, **games):
        super().__init__(league)
        self.games, self.read = games, []

    def standings(self, ssgt):
        return [Standing("Alpha", "A", 1, team_uuid="ua"), Standing("Beta", "B", 2, team_uuid="ub"), Standing("Gamma", "C", 3, team_uuid="uc")]

    def club_games(self, uuid):
        self.read.append(uuid)
        return {"g1": Fixture("2099-12-26", "17:00", "Alpha", "Beta", "Arena", home_uuid="ua", away_uuid="ub"),
                "g0": Fixture("2000-12-20", "17:00", "Alpha", "Beta", "Arena", 1, 0, "final", home_uuid="ua", away_uuid="ub")}  # both clubs list a game: one row


def test_sync_fixtures_reads_the_clubs_games_for_shl_resolves_their_ids_and_keeps_the_asked_days():
    store, site = FixtureStore([season(state="active")]), FixtureSite("shl")
    importer(store, sites={"shl": site}).import_fixtures("shl")
    assert site.read == ["ua", "ub", "uc"]
    (league, rows, first, last), = store.fixtures
    assert rows == [Fixture("2099-12-26", "17:00", "Alpha", "Beta", "Arena", home_id="A", away_id="B", home_uuid="ua", away_uuid="ub")]  # the played game of 2000 is before today
    assert last is None
    only = FixtureStore([season(state="active")])
    importer(only, sites={"shl": site}).sync_fixtures("shl", "2099-12-26", "2099-12-26", {"ub"})
    assert site.read[-1:] == ["ub"] and only.fixtures[0][2:] == ("2099-12-26", "2099-12-26")


def test_sync_fixtures_for_the_swehockey_leagues_reads_the_schedule_and_ends_a_game_with_a_result_after_its_length():
    class Swe:
        def fixtures(self, series):
            return [Fixture("2099-12-27", "15:00", "Alpha HC", "Beta IF"), Fixture("2000-01-01", "15:00", "Alpha HC", "Beta IF", home_goals=2, away_goals=1, state="live")]
    store = FixtureStore([season("sdhl", state="active", swe_regular=7, swe_playoff=7)])
    importer(store, Swe(), sites={"sdhl": GameSite("sdhl")}).sync_fixtures("sdhl", "2000-01-01")
    (_, rows, _, _), = store.fixtures
    assert [(f.played_on, f.state, f.home_id, f.away_id) for f in rows] == [("2099-12-27", "scheduled", "A", "B"), ("2000-01-01", "final", "A", "B")]  # one series read once
    closed = FixtureStore([season()])
    importer(closed, sites={"shl": FixtureSite("shl")}).import_fixtures("shl")
    assert closed.fixtures == []


def test_live_sync_loads_the_whole_schedule_when_none_is_stored_and_looks_again_at_most_hourly():
    at = lambda hhmm: datetime(2026, 12, 22, int(hhmm[:2]), int(hhmm[3:]), tzinfo=timezone.utc)
    clock = {"now": at("10:00")}
    store, site = FixtureStore([season(state="active")], []), FixtureSite("shl")
    live = LiveSync(importer(store, sites={"shl": site}), "shl", now=lambda: clock["now"])
    assert not live.tick() and site.read == ["ua", "ub", "uc"] and store.fixtures[0][2:] == ("2026-12-22", None)  # no game today: all clubs, the season from today
    clock["now"] = at("10:30")
    live.tick()
    assert len(store.fixtures) == 1                                      # not again within the hour
    clock["now"] = at("11:00")
    live.tick()
    assert len(store.fixtures) == 2                                      # an hour on, still nothing stored: looked for again
    store.today = [Fixture("2026-12-26", "17:00", "Alpha", "Beta", home_id="A", away_id="B")]
    clock["now"] = at("12:00")
    live.tick()
    assert len(store.fixtures) == 2                                      # a schedule is stored: nothing to load


def test_live_sync_runs_on_the_swedish_clock_not_utc():
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from models import local_now
    game = Fixture("2026-12-26", "18:00", "Alpha", "Beta")                           # 18:00 Swedish time = 17:00 UTC in winter
    sweden = lambda h, m, y=2026, mo=12, d=26: datetime(y, mo, d, h, m, tzinfo=ZoneInfo("Europe/Stockholm"))
    assert not LiveSync.due([game], sweden(17, 59)) and LiveSync.due([game], sweden(18, 0))
    summer = Fixture("2027-07-10", "19:00", "Alpha", "Beta")                          # 19:00 Swedish time = 17:00 UTC in summer
    assert not LiveSync.due([summer], sweden(18, 59, 2027, 7, 10)) and LiveSync.due([summer], sweden(19, 0, 2027, 7, 10))
    assert local_now().utcoffset() in (timedelta(hours=1), timedelta(hours=2)) and local_now().tzinfo == ZoneInfo("Europe/Stockholm")


def test_live_sync_reads_only_between_a_games_start_and_its_end_for_the_clubs_playing():
    at = lambda hhmm: datetime(2026, 12, 26, int(hhmm[:2]), int(hhmm[3:]), tzinfo=timezone.utc)
    f = lambda starts, state="scheduled": Fixture("2026-12-26", starts, "Alpha", "Beta", home_id="A", away_id="B", state=state)
    games = [f("15:00"), f("19:00")]

    def run(now, rows):
        store, site = FixtureStore([season(state="active")], rows), FixtureSite("shl")
        return LiveSync(importer(store, sites={"shl": site}), "shl", now=lambda: at(now)).tick(), site.read, store.fixtures
    assert run("14:58", games)[:2] == (False, [])                       # before the first start: nothing fetched
    ran, read, saved = run("15:00", games)
    assert ran and read == ["ua", "ub"] and saved[0][2:] == ("2026-12-26", "2026-12-26")  # only the clubs playing, only today
    assert run("16:30", [f("15:00", "live"), f("19:00")])[0]            # still on
    assert not run("17:30", [f("15:00", "final"), f("19:00")])[0]       # over, the next one not started
    assert run("19:01", [f("15:00", "final"), f("19:00")])[0]           # the next round starts with the 19:00 game
    assert not run("20:30", [f("15:00", "final"), f("19:00", "final")])[0]
    assert not run("23:00", [f("15:00", "live")])[0]                    # a game that never ends is dropped after the window


def test_import_profiles_saves_found_players_only():
    store = GameStore([], missing=["u1"])
    imp = importer(store, sites={"shl": GameSite("shl", profile=PlayerProfile("u1", "Ann")), "sdhl": GameSite("sdhl")})
    imp.import_profiles("shl")
    assert store.profiles == [("shl", "u1")]  # sdhl has no page for it
    store2 = GameStore([], missing=["u1"])
    importer(store2, sites={"shl": GameSite("shl"), "sdhl": GameSite("sdhl")}).import_profiles("shl")
    assert store2.profiles == []


def test_import_game_logs_only_for_leagues_with_logs_and_refetches_the_active_season():
    log = [SkaterGame("u", "2026-01-01", "A", "B", "regular", "Regular season")]
    store = GameStore([season(state="active"), season("sdhl")], to_log=["u"])
    importer(store, sites={"shl": GameSite("shl", log=log), "sdhl": GameSite("sdhl")}).import_game_logs("shl")
    assert store.logs == [("shl", "2025/2026", True)] and store.saved == [("shl", "2025/2026", "u", 1)]


def test_fill_team_uuids_fetches_each_season_until_no_club_lacks_one():
    store = GameStore([], no_uuid=[{"league": "shl", "season": "2025/2026", "ssgt": "a"}, {"league": "shl", "season": "2024/2025", "ssgt": "b"}])
    importer(store, sites={"shl": GameSite("shl")}).fill_team_uuids("shl")
    assert store.written == [("shl", "2025/2026"), ("shl", "2024/2025")]


class LoadStore(FakeStore):
    """FakeStore that remembers which closed seasons are loaded and records the markers the importer sets."""

    def __init__(self, seasons, loaded=()):
        super().__init__(seasons=seasons)
        self.all, self.loaded = seasons, set(loaded)

    def seasons(self, league=None):
        return self.all

    def is_loaded(self, league, season, stage, step):
        return (league, season, stage, step) in self.loaded

    def replace_stats(self, kind, league, season, stage, rows):
        self.written.append((kind.__name__, stage))



class CountingSite:
    """A league site whose stat calls are counted (and can be made to fail)."""

    def __init__(self, league="shl", fail=False):
        self.league, self.calls, self.fail = LEAGUES[league], [], fail

    def skaters(self, ssgt, state):
        self.calls.append(("skaters", ssgt))
        if self.fail:
            raise requests.HTTPError("500")
        return []

    def goalies(self, ssgt, state):
        self.calls.append(("goalies", ssgt))
        if self.fail:
            raise requests.HTTPError("500")
        return []

    def game_records(self, ssgt):
        self.calls.append(("games", ssgt))
        return []


CLOSED = {"league": "shl", "name": "2000/2001", "ssgt": "r", "state": "closed", "playoff_ssgt": "p", "playoff_state": "closed",
          "swe_regular": None, "swe_playoff": None}


def test_refresh_is_due_when_never_run_or_a_day_old():
    now = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
    assert refresh_due(None, now)
    assert not refresh_due(now - timedelta(hours=23), now)
    assert refresh_due(now - timedelta(hours=24), now)


def test_a_closed_stage_already_loaded_is_not_fetched_again():
    store, site = LoadStore([CLOSED], loaded={("shl", "2000/2001", "regular", "stats"), ("shl", "2000/2001", "playoffs", "stats")}), CountingSite()
    importer(store, sites={"shl": site}).refresh_summaries("shl")
    assert site.calls == [] and store.marked == []


def test_a_closed_stage_is_fetched_once_and_then_marked_loaded():
    store, site = LoadStore([CLOSED]), CountingSite()
    importer(store, sites={"shl": site}).refresh_summaries("shl")
    assert ("skaters", "r") in site.calls and ("goalies", "p") in site.calls
    assert ("shl", "2000/2001", "regular", "stats") in store.marked and ("shl", "2000/2001", "playoffs", "stats") in store.marked


def test_an_active_season_is_refreshed_every_time_and_never_marked():
    active = {**CLOSED, "state": "active", "playoff_state": None, "playoff_ssgt": None}
    store, site = LoadStore([active], loaded={("shl", "2000/2001", "regular", "stats")}), CountingSite()
    importer(store, sites={"shl": site}).refresh_summaries("shl")
    assert ("skaters", "r") in site.calls and store.marked == []


def test_a_failed_fetch_is_not_marked_so_it_is_tried_again_next_time():
    store, site = LoadStore([{**CLOSED, "playoff_ssgt": None, "playoff_state": None}]), CountingSite(fail=True)
    importer(store, sites={"shl": site}).refresh_summaries("shl")
    assert ("shl", "2000/2001", "regular", "stats") not in store.marked  # the regular season failed: tried again next time


def test_games_of_a_closed_stage_are_fetched_once():
    loaded = LoadStore([CLOSED], loaded={("shl", "2000/2001", "regular", "games")})
    site = CountingSite()
    importer(loaded, sites={"shl": site}).import_games("shl")
    assert [c for c in site.calls if c[0] == "games"] == [("games", "p")]  # only the playoffs, which are not loaded yet
    assert ("shl", "2000/2001", "playoffs", "games") in loaded.marked and ("shl", "2000/2001", "regular", "games") not in loaded.marked


def test_champion_of_a_closed_playoff_is_looked_up_once_even_when_none_is_found():
    seasons = [{"league": "shl", "name": "2019/2020", "playoff_ssgt": "p", "swe_playoff": None}]
    store = LoadStore([])
    store.seasons_without_champion = lambda league=None: seasons
    imp = importer(store)
    imp.champions = type("F", (), {"find": lambda self, s, teams, finals=None: None})()
    imp.update_champions("shl")
    assert store.marked == [("shl", "2019/2020", "playoffs", "champion")]
    store2 = LoadStore([], loaded={("shl", "2019/2020", "playoffs", "champion")})
    store2.seasons_without_champion = lambda league=None: seasons
    finder = type("F", (), {"find": lambda self, s, teams, finals=None: (_ for _ in ()).throw(AssertionError("searched again"))})()
    imp2 = importer(store2)
    imp2.champions = finder
    imp2.update_champions("shl")


class TeamStore(LoadStore):
    """LoadStore that knows which seasons have team totals stored."""

    def __init__(self, seasons, stored=()):
        super().__init__(seasons)
        self.stored, self.saved = set(stored), []

    def team_stats_loaded(self, league, season):
        return (league, season) in self.stored

    def replace_team_seasons(self, league, season, rows):
        self.saved.append((league, season, [t.team_uuid for t in rows]))


class TeamSite:
    def __init__(self, fail=()):
        self.league, self.calls, self.fail = LEAGUES["shl"], [], set(fail)

    def team_seasons(self, season, ssgt, state):
        self.calls.append(season)
        if season in self.fail:
            raise requests.HTTPError("500")
        return [TeamSeason(season, "u1", gf=1)]


def test_team_stats_of_a_closed_season_are_fetched_once_and_active_ones_every_time():
    closed = {**CLOSED, "name": "2000/2001"}
    active = {**CLOSED, "name": "2026/2027", "state": "active", "playoff_state": None, "playoff_ssgt": None}
    store, site = TeamStore([closed, active], stored={("shl", "2000/2001")}), TeamSite()
    importer(store, sites={"shl": site}).import_team_stats("shl")
    assert site.calls == ["2026/2027"] and store.saved == [("shl", "2026/2027", ["u1"])]


def test_a_season_whose_team_tables_fail_is_skipped_and_tried_next_time():
    store, site = TeamStore([{**CLOSED, "name": "1999/2000"}, CLOSED]), TeamSite(fail={"1999/2000"})
    importer(store, sites={"shl": site}).import_team_stats("shl")
    assert store.saved == [("shl", "2000/2001", ["u1"])]


class ClubStore(LoadStore):
    """Rows without a club key: (season, team code) pairs, the uuids later seasons give each code, and each season's clubs."""

    def __init__(self):
        super().__init__([])
        self.set = []

    def rows_without_club(self, league):
        return [("2011/2012", "AIK"), ("2011/2012", "Linköpings HC"), ("2011/2012", "Ormsta HC"), ("2011/2012", "Nowhere IK"),
                ("2011/2012", "OIK")] if league == "sdhl" else []

    def code_clubs(self, league):
        return {"AIK": "f7c8-ebbfpOmDR"}

    def league_teams(self, league, season=None):
        return {"41c4-f497qK7AF": "Linköpings HC", "swe:Ormsta HC": "Ormsta HC", "f7c8-ebbfpOmDR": "AIK", "OIK": "Örebro"}

    def club_keys(self):
        return {"41c4-f497qK7AF": "41c4-f497qK7AF", "swe:Ormsta HC": "swe:Ormsta HC", "f7c8-ebbfpOmDR": "f7c8-ebbfpOmDR", "OIK": "OIK"}

    def set_row_club(self, league, season, code, key):
        self.set.append((league, season, code, key))


def test_rows_without_a_club_uuid_get_the_code_seen_later_or_that_seasons_club_by_name():
    store = ClubStore()
    importer(store).fill_row_clubs("sdhl")
    assert store.set == [("sdhl", "2011/2012", "AIK", "f7c8-ebbfpOmDR"), ("sdhl", "2011/2012", "Linköpings HC", "41c4-f497qK7AF"),
                         ("sdhl", "2011/2012", "Ormsta HC", "swe:Ormsta HC"), ("sdhl", "2011/2012", "OIK", "OIK")]
    # 'Nowhere IK' matches no club: left as it is; 'OIK' is the team id of a club gone before the site had uuids (Örebro)


class ClubSite:
    def __init__(self, fail=()):
        self.league, self.calls, self.fail = LEAGUES["shl"], [], set(fail)

    def club(self, uuid):
        self.calls.append(uuid)
        if uuid in self.fail:
            raise requests.HTTPError("500")
        return ClubInfo("u-" + uuid, None, "1921", None, None, None, None, None, None, None, None, None)


class ClubPageStore(LoadStore):
    def __init__(self, uuids):
        super().__init__([])
        self.uuids, self.saved = uuids, []

    def club_uuids(self, league):
        return self.uuids[league]

    def save_club(self, league, c):
        self.saved.append((league, c.team_uuid))


def test_every_club_page_is_fetched_on_each_daily_run_and_a_failed_one_is_skipped():
    store, site = ClubPageStore({"shl": ["a", "bad", "c"], "sdhl": []}), ClubSite(fail={"bad"})
    importer(store, sites={"shl": site}).import_clubs("shl")
    assert site.calls == ["a", "bad", "c"] and store.saved == [("shl", "u-a"), ("shl", "u-c")]


class SweLeagueStore(LoadStore):
    """What a Swehockey-only league's import asks the store: its seasons, standings and closing."""

    def __init__(self, seasons, with_standings=()):
        super().__init__(seasons)
        self.known, self.with_standings, self.saved_seasons, self.standings, self.closed = {s["name"]: s for s in seasons}, set(with_standings), [], [], []

    def seasons(self, league=None):
        return [s for s in self.all if league in (None, s["league"])]

    def known_seasons(self, league):
        return self.known

    def swehockey_done(self, league):
        return set()

    def newest_season(self, league):
        return max([s["name"] for s in self.all], default=None)

    def save_swe_season(self, league, name, state, regular, playoff, series=()):
        self.saved_seasons.append((league, name, state, regular, playoff))
        self.series = getattr(self, "series", {}) | {(league, name): series}
        self.all.append({"league": league, "name": name, "state": state, "swe_regular": regular, "swe_playoff": playoff, "ssgt": None})

    def has_standings(self, league, name):
        return (league, name) in self.with_standings

    def save_standings(self, league, season, rows):
        self.standings.append((league, season, [r.team for r in rows]))

    def close_season(self, league, name):
        self.closed.append((league, name))


class LeagueSeasonsSwe:
    def __init__(self, found):
        self.found, self.asked, self.tables = found, [], {}

    def league_seasons(self, league, skip):
        self.asked.append((league.key, skip))
        return self.found

    def standings(self, series):
        return [Standing(f"Club {series}", "", 1, 10, 7, 0, 3, 0, 30, 20, 21)]


def swe_season(name, state="closed", regular=1, **kw):
    return {"league": "ndhl_norra", "name": name, "ssgt": None, "state": state, "playoff_ssgt": None, "playoff_state": None, "swe_regular": regular, "swe_playoff": None, **kw}


def test_a_second_regular_series_joins_the_regular_season_stage():
    s = swe_season("2023/2024", "closed", 21043)
    assert list(stages(s, {"regular": [21044], "playout": [22424]})) == [
        ("regular", None, "closed", [21043, 21044]), ("playoffs", None, "closed", []), ("playout", None, "closed", [22424])]


def test_more_playoff_series_join_the_playoffs_stage():
    s = swe_season("2024/2025", "closed", 16286, swe_playoff=17680)
    assert list(stages(s, {"playoff": [17681, 17561]}))[1] == ("playoffs", None, "closed", [17680, 17681, 17561])


class GroupStore(SweLeagueStore):
    def swe_series(self, league, season=None):
        return [{"season": "2025/2026", "series_id": 18270, "name": "Hockeyettan Norra"}, {"season": "2025/2026", "series_id": 18271, "name": "Hockeyettan Södra"}]

    def save_standings(self, league, season, rows):
        self.standings.append((league, season, [(r.team, r.group) for r in rows]))


def test_a_merged_leagues_standings_come_from_every_regular_series_each_row_tagged_with_its_group():
    store = GroupStore([swe_season("2025/2026", "closed", 18270, league="hockeyettan")])
    importer(store, LeagueSeasonsSwe({})).import_swe_league("hockeyettan")
    assert store.standings == [("hockeyettan", "2025/2026", [("Club 18270", "Norra"), ("Club 18271", "Södra")])]
    store = SweLeagueStore([swe_season("2025/2026", "closed", 19820)])  # a league with one regular series has no groups
    importer(store, LeagueSeasonsSwe({})).import_swe_league("ndhl_norra")
    assert store.standings == [("ndhl_norra", "2025/2026", ["Club 19820"])]


def test_a_swehockey_only_league_adds_its_seasons_with_the_newest_active_and_loads_their_standings():
    store = SweLeagueStore([])
    swe = LeagueSeasonsSwe({"2026/2027": {"regular": 20958, "playoff": None, "series": [(20958, "NDHL Norra")]}, "2025/2026": {"regular": 19820, "playoff": None, "series": []}})
    importer(store, swe).import_swe_league("ndhl_norra")
    assert store.series[("ndhl_norra", "2026/2027")] == [(20958, "NDHL Norra")]  # the season's whole series menu is stored with it
    assert sorted(store.saved_seasons) == [("ndhl_norra", "2025/2026", "closed", 19820, None), ("ndhl_norra", "2026/2027", "active", 20958, None)]
    assert sorted(store.standings) == [("ndhl_norra", "2025/2026", ["Club 19820"]), ("ndhl_norra", "2026/2027", ["Club 20958"])]


def test_a_swehockey_only_league_keeps_closed_standings_refreshes_the_active_ones_and_closes_a_season_a_newer_one_replaced():
    old, new = swe_season("2025/2026", "active", 19820), swe_season("2026/2027", "active", 20958)
    store = SweLeagueStore([old, new, swe_season("2024/2025", "closed", 17204)], with_standings={("ndhl_norra", "2024/2025")})
    importer(store, LeagueSeasonsSwe({})).import_swe_league("ndhl_norra")
    assert [s[1] for s in store.standings] == ["2025/2026", "2026/2027"]  # the closed, stored table is not fetched again
    assert store.closed == [("ndhl_norra", "2025/2026")]  # its final table was saved first


def test_a_swehockey_only_league_survives_swehockey_being_down():
    class Down(LeagueSeasonsSwe):
        def league_seasons(self, league, skip):
            raise requests.ConnectionError("down")
    store = SweLeagueStore([swe_season("2025/2026", "closed", 19820)], with_standings={("ndhl_norra", "2025/2026")})
    importer(store, Down({})).import_swe_league("ndhl_norra")
    assert store.saved_seasons == [] and store.standings == []


def test_games_of_a_swehockey_only_league_come_from_its_schedule_without_any_league_site():
    class Swe:
        def schedule(self, series):
            return [GameRecord("swe:1", "2026-01-01", home_name="Alpha HC", away_name="Beta", home_goals=2, away_goals=1)]
    store = GameStore([season("ndhl_norra", ssgt=None, swe_regular=7)])
    importer(store, Swe(), sites={}).import_games("ndhl_norra")
    assert store.replaced[0][1:4] == ("ndhl_norra", "2025/2026", "regular") and store.replaced[0][4][0].home_id == "A"


def test_game_logs_skip_leagues_without_a_site():
    store = SweLeagueStore([swe_season("2025/2026", "closed", 19820, swe_playoff=5)])
    importer(store, LeagueSeasonsSwe({})).import_game_logs("ndhl_norra")
    assert store.marked == []


def test_a_swehockey_only_leagues_winner_is_its_finals_series_else_its_playoff_page():
    class Swe:
        def final(self, series):
            return {7: ("Alpha HC", "Beta IF"), 5: ("Beta IF", "Alpha HC")}.get(series)  # the group's playoff page names another club than the final
    class Store(FakeStore):
        def swe_series(self, league, season):
            return [{"series_id": 5, "name": "Hockeyettan Slutspel Norra"}, {"series_id": 7, "name": "Hockeyettan Slutspel Finalen"}, {"series_id": 8, "name": "Final HockeyAllsvenskan"}]
    seasons = [{"league": "hockeyettan", "name": "2025/2026", "playoff_ssgt": None, "swe_playoff": 5}]
    store = Store(teams={"1": "Alpha HC", "2": "Beta IF"}, seasons=seasons)
    imp = importer(store, Swe())
    assert imp.final_series("hockeyettan", "2025/2026") == ([7], [8]) and imp.final_series("shl", "2025/2026") == ([], [])
    imp.update_champions("hockeyettan")
    assert store.champions == [("hockeyettan", "2025/2026", "1", "Alpha HC", "2")]  # the Finalen decides, not the Norra page


def test_summaries_of_a_swehockey_only_league_are_filled_from_swehockey_and_marked_loaded():
    store = LoadStore([swe_season("2025/2026", "closed", 19820)])
    swe = FakeSwe(SKATERS, GOALIES)
    importer(store, swe).refresh_summaries("ndhl_norra")
    assert swe.asked == 1 and ("ndhl_norra", "2025/2026", "regular", "stats") in store.marked


class LogoStore:
    def __init__(self, missing):
        self.missing, self.saved = missing, {}

    def swe_teams_without_logo(self, league=None):
        return self.missing

    def save_logo_url(self, team_id, url):
        self.saved[team_id] = url


class ClubsSwe:
    def __init__(self, clubs):
        self._clubs, self.asked = clubs, 0

    def clubs(self):
        self.asked += 1
        return self._clubs


def test_logos_of_swehockey_only_clubs_come_from_the_district_pages_by_name():
    from models import DistrictClub
    clubs = [DistrictClub("Piteå", "u/pitea.png", "Norrbotten", "Region Norr"), DistrictClub("Visby Roma", "u/visby.png", "Gotland", "Region Öst"),
             DistrictClub("Västerås", "u/vasteras.png", "Västmanland", "Region Väst")]
    store = LogoStore({"swe:Piteå HC": "Piteå HC", "swe:Visby/Roma HK": "Visby/Roma HK", "swe:Okänd IF": "Okänd IF"})
    importer(store, ClubsSwe(clubs)).import_club_logos("ndhl_norra")
    assert store.saved == {"swe:Piteå HC": "u/pitea.png", "swe:Visby/Roma HK": "u/visby.png"}  # an unknown club keeps no logo


def test_no_district_page_is_fetched_when_every_club_has_a_logo_or_swehockey_is_down():
    swe = ClubsSwe([])
    importer(LogoStore({}), swe).import_club_logos("ndhl_norra")
    assert swe.asked == 0

    class Down:
        def clubs(self):
            raise requests.ConnectionError("down")
    importer(LogoStore({"swe:A": "A"}), Down()).import_club_logos("ndhl_norra")


class QueueStore:
    """The shared import queue and refresh states the Worker uses (what db.Store does with import_job and import_state)."""

    def __init__(self, states=None):
        self.jobs, self.states, self.next_id = [], dict(states or {}), 1

    def enqueue(self, league):
        if any(j["league"] == league and j["state"] in ("queued", "running") for j in self.jobs):
            return False
        self.jobs.append({"id": self.next_id, "league": league, "state": "queued", "error": None})
        self.next_id += 1
        return True

    def claim_job(self, worker):
        job = next((j for j in self.jobs if j["state"] == "queued"), None)
        if job:
            job["state"], job["worker"] = "running", worker
        return job

    def finish_job(self, job_id, error):
        job = next(j for j in self.jobs if j["id"] == job_id)
        job["state"], job["error"] = ("failed" if error else "done"), error

    def get_state(self, key):
        return self.states.get(key)

    def set_state(self, key):
        self.states[key] = NOW


NOW = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)


class RecordingImporter(Importer):
    """Records the league steps import_league runs, in order; `fail` makes one of them raise."""

    def __init__(self, store, fail=None, **kw):
        super().__init__(store, {}, FakeSwehockey(), pause=0, **kw)
        self.ran, self.fail = [], fail
        for step in ("discover_seasons", "discover_swehockey", "league_standings", "import_swe_league", "import_club_logos", "fetch_logos", "fix_grey_colours",
                     "refresh_summaries", "series_tables", "import_cups", "update_champions", "fill_team_uuids", "fill_row_clubs", "import_games", "import_fixtures", "import_team_stats",
                     "import_clubs", "import_profiles", "import_game_logs"):
            setattr(self, step, (lambda name: lambda league: self._step(name, league))(step))

    def _step(self, name, league):
        if name == self.fail:
            raise requests.ConnectionError("down")
        self.ran.append((name, league))


def test_import_league_runs_the_steps_of_a_site_league_then_marks_its_refresh():
    store = QueueStore()
    imp = RecordingImporter(store)
    imp.import_league("shl")
    assert [s for s, _ in imp.ran] == ["discover_seasons", "discover_swehockey", "league_standings", "import_club_logos", "fetch_logos", "fix_grey_colours",
                                       "refresh_summaries", "series_tables", "import_cups", "update_champions", "fill_team_uuids", "fill_row_clubs",
                                       "import_games", "import_fixtures", "import_team_stats", "import_clubs", "import_profiles", "import_game_logs"]
    assert {l for _, l in imp.ran} == {"shl"} and store.states == {"refresh:shl": NOW}


def test_import_league_of_a_swehockey_only_league_loads_its_seasons_from_swehockey():
    imp = RecordingImporter(QueueStore())
    imp.import_league("ndhl_norra")
    assert imp.ran[0] == ("import_swe_league", "ndhl_norra") and ("discover_seasons", "ndhl_norra") not in imp.ran


def test_a_failed_league_import_does_not_mark_its_refresh_so_it_is_due_again():
    store = QueueStore()
    with_error = RecordingImporter(store, fail="refresh_summaries")
    with __import__("pytest").raises(requests.ConnectionError):
        with_error.import_league("shl")
    assert store.states == {}


def test_a_finished_league_import_tells_the_frontend_to_refresh_that_league():
    http = FakeHttp()
    RecordingImporter(QueueStore(), http=http, frontend=("http://hockey-stats-app:8501", "s3cret")).import_league("shl")
    assert http.posts == [("http://hockey-stats-app:8501/api/revalidate",
                           {"json": {"league": "shl"}, "headers": {"x-revalidate-secret": "s3cret"}, "timeout": 10})]


def test_the_frontend_notice_is_optional_and_its_failure_does_not_fail_the_import():
    http = FakeHttp()
    RecordingImporter(QueueStore(), http=http).import_league("shl")
    assert http.posts == []  # no frontend configured (a one-off load from a script)
    store = QueueStore()
    RecordingImporter(store, http=FakeHttp(post_error=requests.ConnectionError("down")), frontend=("http://x", "s")).import_league("shl")
    assert store.states == {"refresh:shl": NOW}  # the frontend being down only delays its update until its cache expires


def test_worker_queues_only_the_leagues_whose_refresh_is_due_and_looks_once_an_hour():
    from importer import Worker, refresh_key
    store = QueueStore({refresh_key("shl"): NOW - timedelta(hours=2), refresh_key("sdhl"): NOW - timedelta(hours=25)})
    clock = [NOW]
    w = Worker(RecordingImporter(store), "w1", now=lambda: clock[0])
    w.schedule()
    assert [j["league"] for j in store.jobs] == ["sdhl", "hockeyallsvenskan", "hockeyettan", "hockeyettan_norra", "hockeyettan_sodra", "hockeyettan_ostra", "hockeyettan_vastra", "ndhl", "ndhl_norra", "ndhl_sodra",
                                                 "u19", "u19_norra", "u19_sodra"]  # SHL refreshed 2 hours ago: not due; the others never were
    clock[0] = NOW + timedelta(minutes=30)
    w.schedule()
    assert len(store.jobs) == 13  # not looked at again within the hour


def test_worker_runs_one_queued_league_and_marks_the_job_done_or_failed_without_stopping():
    from importer import Worker
    store = QueueStore()
    store.enqueue("shl"); store.enqueue("sdhl")
    w = Worker(RecordingImporter(store, fail=None), "w1")
    assert w.work_once() and [j["state"] for j in store.jobs] == ["done", "queued"]
    bad = Worker(RecordingImporter(store, fail="discover_seasons"), "w2")
    assert bad.work_once() and store.jobs[1]["state"] == "failed" and "ConnectionError" in store.jobs[1]["error"]
    assert not bad.work_once()  # nothing left


def test_two_workers_on_one_queue_never_take_the_same_league():
    from importer import Worker
    store = QueueStore()
    for league in ("shl", "sdhl", "ndhl_norra"):
        store.enqueue(league)
    w1, w2 = Worker(RecordingImporter(store), "w1"), Worker(RecordingImporter(store), "w2")
    w1.work_once(); w2.work_once()
    assert [j["worker"] for j in store.jobs[:2]] == ["w1", "w2"] and store.jobs[2]["state"] == "queued"
    assert sorted(j["league"] for j in store.jobs[:2]) == ["sdhl", "shl"]



def test_stages_list_the_series_read_as_stages_of_their_own_after_regular_season_and_playoffs():
    s = swe_season("2018/2019", "closed", 9168, swe_playoff=9426)
    assert list(stages(s, {"final": [9425], "direktkval": [9428, 9429]})) == [
        ("regular", None, "closed", [9168]), ("playoffs", None, "closed", [9426]),
        ("final", None, "closed", [9425]), ("direktkval", None, "closed", [9428, 9429])]
    assert list(stages(swe_season("2025/2026", "closed", None))) == [("regular", None, "closed", []), ("playoffs", None, "closed", [])]


class SeriesStore(LoadStore):
    """A Swehockey-only league's store with a season's stored menu, recording each replaced stage with its rows' clubs."""

    def __init__(self, seasons, menu=(), loaded=()):
        super().__init__(seasons, loaded)
        self.menu, self.replaced_rows = list(menu), []

    def swe_series(self, league, season):
        return [{"series_id": sid, "name": name} for sid, name in self.menu]

    def replace_stats(self, kind, league, season, stage, rows):
        self.replaced_rows.append((stage, kind.__name__, [r.team_code for r in rows]))


class SeriesSwe:
    """Swehockey pages by series id: {series id: (skaters, goalies)}."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def players(self, series):
        self.asked.append(series)
        return self.pages.get(series, ([], []))

    def schedule(self, series):
        return []


def ha_season(name, state, regular, playoff=None):
    return swe_season(name, state, regular, league="hockeyallsvenskan", swe_playoff=playoff)


MENU_2019 = [(9168, "HockeyAllsvenskan"), (9426, "HA Slutspelsserien"), (9425, "HockeyAllsvenska finalen"), (9428, "Direktkval till SHL"),
             (9427, "Play Off inför direktkval")]


def test_a_series_read_as_a_stage_replaces_its_rows_from_each_of_its_series_and_is_marked_loaded_once_closed():
    store = SeriesStore([ha_season("2018/2019", "closed", 9168, 9426)], menu=MENU_2019)
    swe = SeriesSwe({9425: (SKATERS, []), 9428: ([SweSkater("Alpha HC", "Ann", gp=1, tp=1)], []),
                     9427: ([SweSkater("Beta HC", "Bo", gp=1, tp=1)], [])})
    importer(store, swe).refresh_summaries("hockeyallsvenskan")
    assert ("final", "Skater", ["Alpha HC"]) in store.replaced_rows  # the final's rows, named by the club as Swehockey writes it
    assert ("direktkval", "Skater", ["Alpha HC"]) in store.replaced_rows
    assert ("direktkval_playoff", "Skater", ["Beta HC"]) in store.replaced_rows  # its own stage: the two series share clubs and players
    assert all(stage in ("final", "direktkval", "direktkval_playoff") for stage, _, _ in store.replaced_rows if stage not in ("regular", "playoffs"))
    assert ("hockeyallsvenskan", "2018/2019", "final", "stats") in store.marked
    assert 9425 in swe.asked and 9428 in swe.asked and 9427 in swe.asked


def test_an_active_season_reads_its_series_stages_on_every_run_and_never_marks_them():
    store = SeriesStore([ha_season("2026/2027", "active", 20962, 22156)], menu=[(20962, "HockeyAllsvenskan"), (22157, "Play Out HockeyAllsvenskan")])
    swe = SeriesSwe({22157: (SKATERS, GOALIES)})
    importer(store, swe).refresh_summaries("hockeyallsvenskan")
    assert ("playout", "Skater", ["Alpha HC"]) in store.replaced_rows
    assert not [m for m in store.marked if m[2] == "playout"]


def test_a_failed_series_read_is_not_marked_so_it_is_read_again():
    class Down(SeriesSwe):
        def players(self, series):
            if series == 9425:
                raise requests.ConnectionError("down")
            return super().players(series)
    store = SeriesStore([ha_season("2018/2019", "closed", 9168, 9426)], menu=MENU_2019)
    importer(store, Down({})).refresh_summaries("hockeyallsvenskan")
    assert not [m for m in store.marked if m[2] == "final"]


def test_games_of_a_series_read_as_a_stage_come_from_each_of_its_series():
    class HAGameStore(GameStore):
        def swe_series(self, league, season):
            return [{"series_id": sid, "name": name} for sid, name in MENU_2019]

    class Swe:
        def schedule(self, series):
            return [GameRecord(f"swe:{series}", "2019-03-01", home_name="Alpha HC", away_name="Beta", home_goals=2, away_goals=1)]
    store = HAGameStore([ha_season("2018/2019", "closed", 9168, 9426)])
    importer(store, Swe(), sites={}).import_games("hockeyallsvenskan")
    final = [r for r in store.replaced if r[3] == "final"]
    assert len(final) == 1 and [g.game_uuid for g in final[0][4]] == ["swe:9425"]
    assert sorted(g.game_uuid for r in store.replaced if r[3] == "direktkval" for g in r[4]) == ["swe:9428"]


class TableStore(LoadStore):
    """A Swehockey-only league's store with a season's menu, remembering which series tables are stored and what was saved."""

    def __init__(self, seasons, menu=(), stored=()):
        super().__init__(seasons)
        self.menu, self.stored_tables, self.tables = list(menu), set(stored), []

    def swe_series(self, league, season):
        return [{"series_id": sid, "name": name} for sid, name in self.menu]

    def has_swe_table(self, league, season, series):
        return (league, season, series) in self.stored_tables

    def save_swe_table(self, league, season, series, rows):
        self.tables.append((season, series, [r.team for r in rows]))
        self.stored_tables.add((league, season, series))


class TableSwe:
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def standings(self, series):
        self.asked.append(series)
        return self.pages.get(series, [])


def test_a_qualifier_table_of_a_closed_season_is_stored_once_and_an_empty_series_table_is_not_stored():
    menu = [(9428, "Direktkval till SHL"), (6703, "Kval till HockeyAllsvenskan"), (6700, "Direktkval till SHL")]
    qualifier = [Standing("Alpha HC", "", 1, 6, 4, 0, 2, 0, 20, 10, 8)]
    store = TableStore([ha_season("2015/2016", "closed", 6053)], menu=menu)
    swe = TableSwe({6703: qualifier})
    importer(store, swe).series_tables("hockeyallsvenskan")
    assert store.tables == [("2015/2016", 6703, ["Alpha HC"])]
    importer(store, swe).series_tables("hockeyallsvenskan")
    assert swe.asked.count(6703) == 1 and swe.asked.count(6700) == 2  # the stored table is not fetched again; an empty page is (no marker)


def test_an_active_seasons_series_tables_are_read_again_on_every_run():
    store = TableStore([ha_season("2026/2027", "active", 20962)], menu=[(22157, "Play Out HockeyAllsvenskan")], stored={("hockeyallsvenskan", "2026/2027", 22157)})
    swe = TableSwe({22157: [Standing("Gamma HC", "", 1, 1, 1, 0, 0, 0, 3, 1, 3)]})
    importer(store, swe).series_tables("hockeyallsvenskan")
    assert swe.asked == [22157] and store.tables == [("2026/2027", 22157, ["Gamma HC"])]


def test_series_tables_are_only_asked_of_leagues_with_series_of_their_own():
    store = TableStore([season("shl", state="closed")])
    swe = TableSwe({})
    importer(store, swe).series_tables("shl")
    assert swe.asked == []


class CupStore(TableStore):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.cups = []

    def save_cup(self, league, season, series, ties):
        self.cups.append((season, series, [t.tie for t in ties]))


class CupSwe:
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def cup(self, series):
        self.asked.append(series)
        return self.pages.get(series, [])


def test_import_cups_stores_the_playoff_and_play_out_trees_of_the_season_the_landing_page_shows():
    menu = [(1, "HockeyAllsvenskan"), (2, "Slutspel HockeyAllsvenskan"), (3, "Play Out HockeyAllsvenskan")]
    tree = [CupTie("Finals", "Final 1 (F1)", "A", "B", "")]
    store = CupStore([ha_season("2025/2026", "closed", 1, 2), ha_season("2026/2027", "active", 1, 2)], menu=menu)
    swe = CupSwe({2: tree, 3: tree})
    importer(store, swe).import_cups("hockeyallsvenskan")
    assert swe.asked == [2, 3] and store.cups == [("2026/2027", 2, ["Final 1 (F1)"]), ("2026/2027", 3, ["Final 1 (F1)"])]
    store = CupStore([season("shl", state="active")])
    importer(store, swe).import_cups("shl")  # a league with a site has no trees to read
    assert store.cups == [] and swe.asked == [2, 3]
