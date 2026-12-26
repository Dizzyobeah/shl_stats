import re
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from counts import Honours, GoalieBook, Race, SkaterBook, TeamAsset, TeamMatcher, Title, SearchIndex, fallback_colour


def rows(*seasons):  # (season, [(team, name, rank), ...], state)
    return [{"season": s, "team_id": t, "team_name": n, "rank": r, "state": st} for s, ts, st in seasons for t, n, r in ts]


def test_race_relegation_rename_and_late_entry():
    r = Race.from_rows(rows(
        ("2000/2001", [("A", "Alpha", 1), ("B", "Beta", 2)], "closed"),
        ("2001/2002", [("A", "Alpha FK", 1)], "closed"),                                    # B relegated
        ("2002/2003", [("A", "Alpha FK", 1), ("B", "Beta", 2), ("C", "Gamma", 3)], "closed"),  # B back, C new
    ))
    assert r.seasons == ["2000/2001", "2001/2002", "2002/2003"]
    assert r.teams["A"].counts == [1, 2, 3] and r.teams["A"].name == "Alpha FK"
    assert r.teams["B"].counts == [1, 1, 2]   # total kept through the gap
    assert r.teams["C"].counts == [0, 0, 1]   # zero before entry


def test_race_to_dict_merges_assets_and_gives_a_team_without_one_its_fallback_colour():
    r = Race.from_rows(rows(("2000/2001", [("A", " Alpha ", 1), ("B", "Beta", 2)], "closed")))
    d = r.to_dict({"A": TeamAsset("#fff", "data:x")})
    assert d == {"seasons": ["2000/2001"], "teams": {"A": {"name": "Alpha", "counts": [1], "colour": "#fff", "logo": "data:x"},
                                                      "B": {"name": "Beta", "counts": [1], "colour": fallback_colour("B"), "logo": None}}}


def test_title_board_skips_active_season_and_orders_by_titles():
    t = Title.board(rows(
        ("2000/2001", [("A", "A", 1), ("B", "B", 2)], "closed"),
        ("2001/2002", [("B", "B", 1), ("A", "A", 2)], "closed"),
        ("2002/2003", [("A", "A", 1)], "active"),
        ("2003/2004", [("B", "B", 1)], "closed"),
    ))
    assert [(x.team_id, x.titles) for x in t] == [("B", 2), ("A", 1)] and t[0].seasons == ["2001/2002", "2003/2004"]


def test_team_asset_logo_is_the_logo_route_of_the_team():
    a = TeamAsset.from_row({"team_id": "swe:AIK IF", "colour": "#123", "has_logo": True})
    assert a.colour == "#123" and a.logo == "/logo/swe%3AAIK%20IF"
    assert TeamAsset.from_row({"team_id": "X", "colour": "#123", "has_logo": False}).logo is None


def test_links_point_at_the_league_routes_with_seasons_as_slugs():
    from counts import player_link, season_link, team_link
    assert player_link("shl", "u1") == "/shl/player/u1"
    assert team_link("shl", "SAIK", "2025/2026") == "/shl/team/SAIK?season=2025%2F2026" and team_link("hockeyallsvenskan", "swe:AIK IF") == "/hockeyallsvenskan/team/swe%3AAIK%20IF"
    assert season_link("shl", "2025/2026") == "/shl/season/2025-2026"


def test_team_matcher():
    shl = TeamMatcher({"1": "Skellefteå", "2": "AIK", "3": "HV71", "4": "Luleå/MSSK", "5": "Malmö", "6": "Linköping"})
    m = shl.match
    assert m("Skellefteå AIK") == "1" and m("AIK") == "2" and m("AIK IF") == "2"
    assert m("HV 71") == "3" and m("Luleå HF") == "4" and m("IF Malmö Redhawks") == "5"
    assert m("Linköpings HC") == "6" and m("Ormsta HC") is None


Z = dict(gp=0, tp=0, g=0, a=0, pim=0, gwg=0, ppg=0, sog=0, hits=0, bks=0, plus=0, minus=0, plus_minus=0, toi_seconds=None)


def test_skater_careers_join_idless_rows_and_weight_toi():
    rows = [
        {**Z, "season": "2009/2010", "player_uuid": None, "player_name": "Ann", "team_code": "AAA", "gp": 10, "tp": 5, "g": 2},          # no id, same club the next season
        {**Z, "season": "2010/2011", "player_uuid": "u1", "player_name": "Ann", "team_code": "AAA", "gp": 30, "tp": 20, "g": 9, "toi_seconds": 1200},
        {**Z, "season": "2010/2011", "player_uuid": None, "player_name": "Bob", "team_code": "AAA", "gp": 40, "tp": 30, "g": 1},
        {**Z, "season": "2010/2011", "player_uuid": "x", "player_name": "Cy", "team_code": "AAA"},
        {**Z, "season": "2011/2012", "player_uuid": "y", "player_name": "Cy", "team_code": "AAA"},   # two different Cys
        {**Z, "season": "2000/2001", "player_uuid": None, "player_name": "Cy", "team_code": "AAA", "tp": 1},  # far from both, stays its own
    ]
    r = SkaterBook(rows).careers()
    ann = next(p for p in r if p.name == "Ann")
    assert (ann.tp, ann.gp, ann.teams, ann.toi) == (25, 40, ["AAA"], 1200)   # id-less row merged
    assert r[0].name == "Bob" and r[0].rank == 1 and sum(p.name == "Cy" for p in r) == 3 and r[0].tppg == 75  # hundredths


def test_idless_namesakes_are_not_merged():
    """Old seasons have no player id: two Stefan Nilssons on different clubs in one season are two people, and an
    id-less row twenty years before an id'd namesake is not that namesake."""
    def row(season, team, tp, uuid=None):
        return {**Z, "season": season, "player_uuid": uuid, "player_name": "Stefan", "team_code": team, "gp": 10, "tp": tp}
    rows = [row("1984/1985", "LHF", 1), row("1984/1985", "IFB", 10), row("1985/1986", "LHF", 2), row("1985/1986", "IFB", 20),
            row("1986/1987", "LHF", 3), row("1986/1987", "HV71", 30),   # HV71 is the one with no row this season: IFB's man moved
            row("2010/2011", "XXX", 99, "u1")]
    by_tp = {c.tp: c for c in SkaterBook(rows).careers()}
    assert set(by_tp) == {6, 60, 99}
    assert by_tp[99].uuid == "u1" and by_tp[6].teams == ["LHF"] and by_tp[60].teams == ["IFB", "HV71"]
    assert len({c.uuid for c in by_tp.values() if c.uuid is None}) == 1  # id-less careers carry no uuid


def test_athlete_ids_separate_old_players_and_link_them_to_their_uuid():
    def row(season, team, tp, athlete, uuid=None, name="Stefan"):
        return {**Z, "season": season, "player_uuid": uuid, "athlete_id": athlete, "player_name": name, "team_code": team, "gp": 10, "tp": tp}
    rows = [row("1986/1987", "LHF", 1, "100"), row("1986/1987", "LIF", 10, "200"), row("1987/1988", "LHF", 2, "100"),
            row("1999/2000", "LIF", 5, "200", "u200"),        # athlete 200 has a uuid in a later season: the old rows join it
            row("1990/1991", "XXX", 7, None)]                 # no athlete id (Swehockey): the club heuristic still applies
    by_tp = {c.tp: c for c in SkaterBook(rows).careers()}
    assert set(by_tp) == {3, 15, 7} and by_tp[15].uuid == "u200" and by_tp[3].uuid is None and by_tp[3].teams == ["LHF"]


def test_birthdate_keeps_a_mover_whole_and_two_same_name_forwards_apart():
    """Rows with no uuid or athlete id (Swehockey) are one person per (name, birthdate): moving club changes nothing, and two
    forwards with one name and one club are two people. A site row with the same name and birthdate gives them its uuid."""
    def row(season, team, tp, born, uuid=None, name="Stefan Nilsson"):
        return {**Z, "season": season, "player_uuid": uuid, "athlete_id": None, "born": born, "player_name": name, "team_code": team, "gp": 10, "tp": tp}
    rows = [row("2004/2005", "AAA", 1, "1965-03-01"), row("2005/2006", "BBB", 2, "1965-03-01"), row("2012/2013", "CCC", 4, "1965-03-01"),  # mover, 8 years
            row("2005/2006", "BBB", 20, "1971-07-09"),                                           # same name, same club, other man
            row("2010/2011", "DDD", 8, "1980-01-01", "u1"), row("2005/2006", "EEE", 5, "1980-01-01")]   # the second joins u1 by birthdate
    by_tp = {c.tp: c for c in SkaterBook(rows).careers()}
    assert set(by_tp) == {7, 20, 13} and by_tp[13].uuid == "u1" and by_tp[7].teams == ["AAA", "BBB", "CCC"] and by_tp[20].uuid is None


G = dict(gp=0, gpi=0, svs=0, ga=0, w=0, t=0, l=0, so=0, mip_seconds=0, valid_ranking=True)


def test_goalie_careers_rank_qualified_first():
    rows = [
        {**G, "season": "2007/2008", "player_uuid": "g1", "player_name": "Gus", "team_code": "AAA", "gp": 10, "svs": 270, "ga": 30, "mip_seconds": 36000},
        {**G, "season": "2008/2009", "player_uuid": "g1", "player_name": "Gus", "team_code": "BBB", "gp": 10, "svs": 180, "ga": 20, "mip_seconds": 24000},
        {**G, "season": "2008/2009", "player_uuid": "g2", "player_name": "Hal", "team_code": "AAA", "gp": 5, "svs": 50, "ga": 50, "mip_seconds": 18000},
    ]
    r = GoalieBook(rows).careers()
    gus = next(p for p in r if p.name == "Gus")
    assert gus.svs == 450 and gus.ga == 50 and gus.teams == ["AAA", "BBB"]
    assert gus.svs_pct == 9000 and gus.gaa == 300  # rates in hundredths
    assert r[0].name == "Gus" and r[0].rank == 1 and r[1].name == "Hal"
    rows.append({**G, "season": "2009/2010", "player_uuid": "g3", "player_name": "Ivo", "team_code": "CCC", "gp": 1, "svs": 9, "ga": 0, "mip_seconds": 600, "valid_ranking": False})
    r = GoalieBook(rows).careers()
    assert r[-1].name == "Ivo" and r[-1].rank is None and r[0].rank == 1


def test_missing_stats_stay_blank_not_zero():
    """SDHL has no hits/blocked shots and no goalie minutes, and zero-game goalies have NULL counts."""
    skaters = [{"season": "2025/2026", "player_uuid": "u1", "player_name": "A", "team_code": "X", "gp": 10, "tp": 5, "g": 2, "a": 3,
                "pim": 4, "gwg": 0, "ppg": 1, "sog": 9, "hits": None, "bks": None, "plus": 0, "minus": 0, "plus_minus": 0, "toi_seconds": None}]
    assert SkaterBook(skaters).careers()[0].hits is None
    goalies = [{"season": "2025/2026", "player_uuid": "g1", "player_name": "B", "team_code": "X", "gp": 0, "gpi": None, "svs": None,
                "ga": None, "w": None, "t": None, "l": None, "so": None, "mip_seconds": None, "valid_ranking": False},
               {"season": "2025/2026", "player_uuid": "g2", "player_name": "C", "team_code": "Y", "gp": 3, "gpi": 3, "svs": 70, "ga": 10,
                "w": 1, "t": 0, "l": 2, "so": 0, "mip_seconds": None, "valid_ranking": False}]
    by_name = {g.name: g for g in GoalieBook(goalies).careers()}
    assert by_name["C"].svs_pct == 8750 and by_name["C"].gaa is None and by_name["B"].svs_pct is None


def test_careers_carry_the_player_uuid_unless_the_key_is_a_name():
    rows = [{**Z, "season": "2010/2011", "player_uuid": "u1", "player_name": "Ann", "team_code": "AAA", "gp": 1, "tp": 1},
            {**Z, "season": "2010/2011", "player_uuid": None, "player_name": "Bob", "team_code": "AAA", "gp": 1, "tp": 0}]
    assert {c.name: c.uuid for c in SkaterBook(rows).careers()} == {"Ann": "u1", "Bob": None}


def test_search_finds_players_teams_and_seasons_ignoring_case_and_accents():
    index = SearchIndex(
        players=[("shl", "u1", "Per-Åge Skröder"), ("shl", "u2", "Oscar Lindberg"), ("shl", None, "Old Timer")],
        teams=[("shl", "SAIK", "Skellefteå"), ("sdhl", "4b32-ebbfwH5fA", "SDE HF")],
        seasons=[("shl", "2019/2020"), ("shl", "2018/2019"), ("sdhl", "2019/2020")])
    hits = index.find("skroder")
    assert [(h.kind, h.label, h.url) for h in hits] == [("player", "Per-Åge Skröder (SHL)", "/shl/player/u1")]
    assert [h.label for h in index.find("oscar lind")] == ["Oscar Lindberg (SHL)"]
    assert [h.label for h in index.find("sde")] == ["SDE HF (SDHL)"]  # the league tells same-named clubs apart
    assert index.find("oscar lund") == []
    assert [(h.kind, h.url) for h in index.find("skell")] == [("team", "/shl/team/SAIK")]
    assert [h.url for h in index.find("sde")] == ["/sdhl/team/4b32-ebbfwH5fA"]
    assert [h.url for h in index.find("2019")] == ["/shl/season/2019-2020", "/shl/season/2018-2019", "/sdhl/season/2019-2020"]
    assert index.find("   ") == []


def test_search_offers_at_most_a_few_hits_per_kind():
    index = SearchIndex(players=[("shl", f"u{i}", f"Ann {i}") for i in range(40)], teams=[], seasons=[])
    assert len(index.find("ann")) == SearchIndex.PER_KIND


def test_careers_remember_each_club_with_the_latest_season_it_was_in():
    rows = [
        {**Z, "season": "2024/2025", "player_uuid": "u1", "player_name": "Ann", "team_code": "SKE", "team_uuid": "c1"},
        {**Z, "season": "2025/2026", "player_uuid": "u1", "player_name": "Ann", "team_code": "SKE", "team_uuid": "c1"},
        {**Z, "season": "2025/2026", "player_uuid": "u1", "player_name": "Ann", "team_code": "HV71", "team_uuid": "c2"},
    ]
    c = SkaterBook(rows).careers()[0]
    assert c.clubs == [("SKE", "c1", "2025/2026"), ("HV71", "c2", "2025/2026")]
    assert c.teams == ["SKE", "HV71"]  # the codes, as before


def test_search_hits_name_the_league_by_its_label_when_given():
    index = SearchIndex([], [("hockeyettan", "swe:Luleå HF", "Luleå HF")], [("shl", "2019/2020")], labels={"hockeyettan": "Hockeyettan"})
    assert [h.label for h in index.find("lulea")] == ["Luleå HF (Hockeyettan)"]
    assert [h.label for h in index.find("2019")] == ["2019/2020 (SHL)"]  # without a label: the key in capitals, as before


def test_a_club_without_a_logo_gets_its_own_steady_colour_never_grey():
    a, b = fallback_colour("swe:Ormsta HC"), fallback_colour("swe:Halmstad HF")
    assert a == fallback_colour("swe:Ormsta HC") and a != b       # the same club is the same colour in every process
    assert all(re.fullmatch(r"#[0-9a-f]{6}", c) and c != "#7a869a" for c in (a, b))
    assert TeamAsset.fallback("X") == TeamAsset(fallback_colour("X"), None)




FINALS = [{"name": "2022/2023", "champion_id": "VLH", "finalist_id": "FBK"}, {"name": "2021/2022", "champion_id": "FBK", "finalist_id": "RBK"},
          {"name": "2014/2015", "champion_id": "VLH", "finalist_id": "LHF"}, {"name": "2019/2020", "champion_id": None, "finalist_id": None}]


def test_honours_count_gold_and_finals_from_the_finals_with_the_season_years():
    h = Honours.from_finals(FINALS, "VLH")
    assert (h.golds, h.finals) == (("2022/2023", "2014/2015"), ("2022/2023", "2014/2015"))
    assert (h.gold_line(), h.final_line()) == ("2 st (2015, 2023)", "2 st (2015, 2023)")
    h = Honours.from_finals(FINALS, "FBK")
    assert (h.golds, h.finals) == (("2021/2022",), ("2022/2023", "2021/2022")) and h.final_line() == "2 st (2022, 2023)"
    none = Honours.from_finals(FINALS, "XXX")
    assert (none.golds, none.gold_line(), none.final_line()) == ((), None, None)
