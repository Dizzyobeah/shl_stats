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
    from fetch_seasons import parse_seasons
    rec = "{state:%s,ssgtUuid:%s,gameType:{uuid:g,code:%s,deleted:d,name:n},season:{uuid:u,code:c,deleted:d,name:%s},series:{uuid:v,code:%s}}"
    html = ("<script>window.__INITIAL_STATE__=(function(a,b$,c,d,e,f){return [" + rec % ("a", "b$", "c", "d", "e") + "," + rec % ("a", "b$", "c", "d", "f")
            + "]}(\"closed\",\"qd0-1\",\"regular\",\"2000/2001\",\"SHL\",\"Allsvenskan\"));</script>")
    assert parse_seasons(html) == [{"name": "2000/2001", "ssgt": "qd0-1", "state": "closed"}]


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
