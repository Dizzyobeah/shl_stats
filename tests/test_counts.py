import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from counts import load_seasons, race, titles


def rows(*seasons):  # (season, [(team, rank), ...], state)
    return [{"season": s, "team_id": t, "team_name": n, "rank": r, "state": st} for s, ts, st in seasons for t, n, r in ts]


def test_relegation_rename_and_late_entry():
    r = race(load_seasons(rows(
        ("2000/2001", [("A", "Alpha", 1), ("B", "Beta", 2)], "closed"),
        ("2001/2002", [("A", "Alpha FK", 1)], "closed"),                                    # B relegated
        ("2002/2003", [("A", "Alpha FK", 1), ("B", "Beta", 2), ("C", "Gamma", 3)], "closed"),  # B back, C new
    )))
    t = r["teams"]
    assert t["A"]["counts"] == [1, 2, 3] and t["A"]["name"] == "Alpha FK"
    assert t["B"]["counts"] == [1, 1, 2]   # total kept through the gap
    assert t["C"]["counts"] == [0, 0, 1]   # zero before entry


def test_titles_skip_active_season():
    t = titles(rows(
        ("2000/2001", [("A", "A", 1), ("B", "B", 2)], "closed"),
        ("2001/2002", [("B", "B", 1), ("A", "A", 2)], "closed"),
        ("2002/2003", [("A", "A", 1)], "active"),
    ))
    assert t["A"]["titles"] == 1 and t["B"]["seasons"] == ["2001/2002"]


def test_parse_seasons():
    from importer import parse_seasons
    rec = "{state:%s,ssgtUuid:%s,gameType:{uuid:g,code:%s,deleted:d,name:n},season:{uuid:u,code:c,deleted:d,name:%s},series:{uuid:v,code:%s}}"
    html = ("<script>window.__INITIAL_STATE__=(function(a,b$,c,d,e,f,p1,p2){return [" + rec % ("a", "b$", "c", "d", "e") + ","
            + rec % ("a", "b$", "c", "d", "f") + "," + rec % ("a", "p1", "p2", "d", "e")
            + "]}(\"closed\",\"qd0-1\",\"regular\",\"2000/2001\",\"SHL\",\"Allsvenskan\",\"qd0-2\",\"playoff\"));</script>")
    assert parse_seasons(html) == [{"name": "2000/2001", "ssgt": "qd0-1", "state": "closed", "playoff_ssgt": "qd0-2", "playoff_state": "closed"}]


def test_careers():
    from counts import careers
    z = dict(gp=0, tp=0, g=0, a=0, pim=0, gwg=0, ppg=0, sog=0, hits=0, bks=0, plus=0, minus=0, plus_minus=0, toi_seconds=None)
    rows = [
        {**z, "season": "1990/1991", "player_uuid": None, "player_name": "Ann", "team_code": "AAA", "gp": 10, "tp": 5, "g": 2},          # old season, no id
        {**z, "season": "2010/2011", "player_uuid": "u1", "player_name": "Ann", "team_code": "BBB", "gp": 30, "tp": 20, "g": 9, "toi_seconds": 1200},
        {**z, "season": "2010/2011", "player_uuid": None, "player_name": "Bob", "team_code": "AAA", "gp": 40, "tp": 30, "g": 1},
        {**z, "season": "2010/2011", "player_uuid": "x", "player_name": "Cy", "team_code": "AAA"},
        {**z, "season": "2011/2012", "player_uuid": "y", "player_name": "Cy", "team_code": "AAA"},   # two different Cys
        {**z, "season": "2000/2001", "player_uuid": None, "player_name": "Cy", "team_code": "AAA", "tp": 1},  # ambiguous, stays its own
    ]
    r = careers(rows)
    ann = next(p for p in r if p["name"] == "Ann")
    assert (ann["tp"], ann["gp"], ann["teams"], ann["toi"]) == (25, 40, ["AAA", "BBB"], 1200)   # id-less row merged
    assert r[0]["name"] == "Bob" and r[0]["rank"] == 1 and sum(p["name"] == "Cy" for p in r) == 3


def test_goalie_careers():
    from counts import goalie_careers
    z = dict(gp=0, gpi=0, svs=0, ga=0, w=0, t=0, l=0, so=0, mip_seconds=0, valid_ranking=True)
    rows = [
        {**z, "season": "2007/2008", "player_uuid": "g1", "player_name": "Gus", "team_code": "AAA", "gp": 10, "svs": 270, "ga": 30, "mip_seconds": 36000},
        {**z, "season": "2008/2009", "player_uuid": "g1", "player_name": "Gus", "team_code": "BBB", "gp": 10, "svs": 180, "ga": 20, "mip_seconds": 24000},
        {**z, "season": "2008/2009", "player_uuid": "g2", "player_name": "Hal", "team_code": "AAA", "gp": 5, "svs": 50, "ga": 50, "mip_seconds": 18000},
    ]
    r = goalie_careers(rows)
    gus = next(p for p in r if p["name"] == "Gus")
    assert gus["svs"] == 450 and gus["ga"] == 50 and gus["teams"] == ["AAA", "BBB"]
    assert round(gus["svs_pct"], 2) == 90.0 and round(gus["gaa"], 2) == 3.0
    assert r[0]["name"] == "Gus" and r[0]["rank"] == 1 and r[1]["name"] == "Hal"
    rows.append({**z, "season": "2009/2010", "player_uuid": "g3", "player_name": "Ivo", "team_code": "CCC", "gp": 1, "svs": 9, "ga": 0, "mip_seconds": 600, "valid_ranking": False})
    r = goalie_careers(rows)
    assert r[-1]["name"] == "Ivo" and r[-1]["rank"] is None and r[0]["rank"] == 1


def test_missing_stats_stay_blank_not_zero():
    """SDHL has no hits/blocked shots and no goalie minutes, and zero-game goalies have NULL counts."""
    from counts import careers, goalie_careers
    skaters = [{"season": "2025/2026", "player_uuid": "u1", "player_name": "A", "team_code": "X", "gp": 10, "tp": 5, "g": 2, "a": 3,
                "pim": 4, "gwg": 0, "ppg": 1, "sog": 9, "hits": None, "bks": None, "plus": 0, "minus": 0, "plus_minus": 0, "toi_seconds": None}]
    assert careers(skaters)[0]["hits"] is None
    goalies = [{"season": "2025/2026", "player_uuid": "g1", "player_name": "B", "team_code": "X", "gp": 0, "gpi": None, "svs": None,
                "ga": None, "w": None, "t": None, "l": None, "so": None, "mip_seconds": None, "valid_ranking": False},
               {"season": "2025/2026", "player_uuid": "g2", "player_name": "C", "team_code": "Y", "gp": 3, "gpi": 3, "svs": 70, "ga": 10,
                "w": 1, "t": 0, "l": 2, "so": 0, "mip_seconds": None, "valid_ranking": False}]
    by_name = {g["name"]: g for g in goalie_careers(goalies)}
    assert by_name["C"]["svs_pct"] == 87.5 and by_name["C"]["gaa"] is None
    assert by_name["B"]["svs_pct"] is None
