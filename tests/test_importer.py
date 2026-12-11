import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from importer import ChampionFinder, Importer, StatGaps, brand_colour
from models import Game, Skater
from swehockey import SweGoalie, SweSkater, TeamCodes


def test_stat_gaps_say_what_swehockey_must_fill():
    assert not StatGaps(5, 2, 2).any
    g = StatGaps(0, 0, 0)
    assert g.any and g.needs_skaters and g.needs_goalies
    m = StatGaps(5, 2, 0)   # goalies without minutes (all of SDHL)
    assert m.any and not m.needs_skaters and not m.needs_goalies and m.needs_minutes


def test_brand_colour_picks_the_strong_mid_dark_fill_and_defaults_to_grey():
    assert brand_colour('<svg><path fill="#cc0000"/><path fill="#fff"/></svg>') == "#cc0000"
    assert brand_colour("<svg/>") == "#7a869a"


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
    assert ChampionFinder({"shl": FakeSite(games)}, swe).find(SEASON, TEAMS) == "1" and swe.asked == []


def test_champion_finder_falls_back_to_swehockey_when_games_name_no_club():
    swe = FakeSwehockey(("Rögle BK", "Skellefteå AIK"))
    coded = [Game("1", "SKE", "ROG", 3, 1)]  # shl.se 2017-2022 lists team codes
    assert ChampionFinder({"shl": FakeSite(coded)}, swe).find(SEASON, TEAMS) == "2" and swe.asked == [9]


def test_champion_finder_without_a_games_module_uses_swehockey_only():
    swe = FakeSwehockey(("Skellefteå AIK", "Rögle BK"))
    assert ChampionFinder({"sdhl": FakeSite([])}, swe).find({**SEASON, "league": "sdhl"}, TEAMS) == "1"
    assert ChampionFinder({"shl": FakeSite([])}, FakeSwehockey()).find({**SEASON, "swe_playoff": None, "playoff_ssgt": None}, TEAMS) is None


class FakeStore:
    """Answers the importer's questions from fields and records what it writes."""

    def __init__(self, counts=(0, 0, 0), teams=None, seasons=None):
        self.counts, self.teams, self._seasons = counts, teams or {}, seasons or []
        self.written, self.minutes, self.champions = [], [], []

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

    def seasons_without_champion(self):
        return self._seasons

    def set_champion(self, *a):
        self.champions.append(a)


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
    importer(store, FakeSwe(SKATERS, GOALIES)).fill_from_swehockey("shl", "2000/2001", "regular", 5, codes)
    assert store.written == [("Skater", ["ALP"]), ("Goalie", ["ALP"])]  # Ann is on the site as ALP, so is her team's code for Gus
    assert importer(FakeStore((0, 0, 0)), FakeSwe(SKATERS, GOALIES)).fill_from_swehockey("shl", "s", "regular", 5, TeamCodes()) is None
    assert store.minutes == []


def test_fill_only_sets_minutes_when_goalies_exist_without_them():
    store = FakeStore((5, 1, 0))
    importer(store, FakeSwe(SKATERS, GOALIES)).fill_from_swehockey("sdhl", "2020/2021", "regular", 5, TeamCodes({"Alpha HC": "ALP"}))
    assert store.written == [] and store.minutes == [(9, 7200, True)]


def test_fill_does_nothing_when_nothing_is_missing_or_no_series():
    swe = FakeSwe(SKATERS, GOALIES)
    importer(FakeStore((5, 2, 2)), swe).fill_from_swehockey("shl", "s", "regular", 5, TeamCodes())
    importer(FakeStore((0, 0, 0)), swe).fill_from_swehockey("shl", "s", "regular", None, TeamCodes())
    assert swe.asked == 0


def test_update_champions_stores_the_matched_club_and_skips_stopped_finals():
    seasons = [{"league": "sdhl", "name": "2019/2020", "playoff_ssgt": "p", "swe_playoff": 1},
               {"league": "sdhl", "name": "2022/2023", "playoff_ssgt": None, "swe_playoff": 7}]
    store = FakeStore(teams={"1": "Luleå/MSSK"}, seasons=seasons)
    imp = importer(store)
    imp.champions = type("F", (), {"find": lambda self, s, teams: "1"})()
    imp.update_champions()
    assert store.champions == [("sdhl", "2022/2023", "1", "Luleå/MSSK")]
