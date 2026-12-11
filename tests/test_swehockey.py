import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import swehockey
from counts import final_winner, match_team

row = lambda *cells: "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
SKATER = row(1, 42, "Vainikka, Viivi", "RW", 36, 11, 29, 40, 4, 36, 21, 15, 1, 4, 0, 126, "8.73", 89, 46, 135, "65.93")
GOALIES = [row(1, 29, "Peslarova, Klara", 36, 36, 23, "1331:28", 42, 461, 503, "91.65", "1.89", 1, 17, 5),
           row(2, 31, "Backup, Bea", 36, 30, 5, "100:00", 20, 95, 115, "82.61", "12.00", 0, 1, 4)]


def test_players_by_team():
    page = ('<a id="Brynäs IF"> </a><table>' + row("Rk", "No", "Name") + SKATER + "".join(GOALIES) + "</table>"
            '<a id="HV 71"> </a><table>' + row(1, 1, "Solo, Sam", 36, 36, 36, "2200:00", 90, 900, 990, "90.91", "2.45", 2, 20, 16) + "</table>")
    skaters, goalies = swehockey.players_by_team(page)
    assert skaters == [{"team": "Brynäs IF", "name": "Viivi Vainikka", "rk": 1, "no": 42, "gp": 36, "g": 11, "a": 29, "tp": 40, "pim": 4,
                        "plus": 36, "minus": 21, "plus_minus": 15, "gwg": 1, "ppg": 4, "shg": 0, "sog": 126, "sg_pct": None,
                        "fo_won": 89, "fo_lost": 46, "fo": 135, "fo_pct": None}]
    assert [(g["team"], g["name"], g["gp"], g["gpi"], g["mip"]) for g in goalies] == [
        ("Brynäs IF", "Klara Peslarova", 36, 23, 79888), ("Brynäs IF", "Bea Backup", 30, 5, 6000), ("HV 71", "Sam Solo", 36, 36, 132000)]
    # Over 40% of the team's minutes is ranked; Backup has 6000 of 85888 seconds.
    assert swehockey.ranked(goalies) == {("Brynäs IF", "Klara Peslarova"), ("HV 71", "Sam Solo")}


def test_standings_skip_spacers_and_stop_before_home_table():
    head = row("RK", "Team", "GP", "W", "T", "L", "GF:GA (GD)", "GD", "TP", "OTW", "OTL", "GWSW", "GWSL")
    page = ("<table>" + row("Standings") + head + row(1, "Brynäs IF", 28, 22, 5, 1, "101:36 (65)", 65, 72, 0, 3, 1, 1) + row("")
            + row(2, "MODO Hockey", 28, 18, 4, 6, "75:47 (28)", 28, 61, 2, 0, 1, 1) + row("Home") + head
            + row(1, "Brynäs IF", 14, 12, 1, 1, "53:16 (37)", 37, 37, 0, 1, 0, 0) + "</table>")
    assert swehockey.standings(page) == [
        {"team": "Brynäs IF", "rank": 1, "gp": 28, "w": 22, "l": 1, "otw": 1, "otl": 4, "gf": 101, "ga": 36, "pts": 72},
        {"team": "MODO Hockey", "rank": 2, "gp": 28, "w": 18, "l": 6, "otw": 3, "otl": 1, "gf": 75, "ga": 47, "pts": 61}]


def test_final_from_series_rows():
    series = lambda head, teams, a, b: (f'<td class="tdHeader " colspan="2"><b> {head} </b></td><td><i>x</i></td></tr>'
                                       f'<tr><td class="tdOdd cupGameTeams" colspan="2">{teams}</td><td class="tdOdd"><b>{a} - {b}</b></td>'
                                       '<td>2012-03-10</td><td>Venue</td><td>Wrong order - In games</td><td>9 - 0</td>')
    page = series("Semifinal 2 (SF2)", "Brynäs IF - <strong>Färjestads BK</strong>", 1, 4) + series("Final", "Skellefteå AIK - <strong>Brynäs IF</strong>", 2, 4)
    assert swehockey.final(page) == ("Brynäs IF", "Skellefteå AIK")
    assert swehockey.final(series("Semifinal 1 (SF1)", "A - B", 4, 0)) is None
    # A page without series rows (old SHL): the game list decides.
    old = "<td>2007-04-10</td><td>Arena</td><td>MODO Hockey - Linköpings HC</td><td>3 - 1</td><td>2007-04-12</td><td>Arena</td><td>Linköpings HC - MODO Hockey</td><td>2 - 4</td>"
    assert swehockey.final(old) == ("MODO Hockey", "Linköpings HC")


def test_final_winner_from_games():
    game = lambda d, h, a, hg, ag: {"date": d, "home": h, "away": a, "hg": hg, "ag": ag}
    assert final_winner([game("1", "Brynäs IF", "MODO Hockey", 0, 1)]) == ("MODO Hockey", "Brynäs IF")
    series = [game("1", "A", "B", 1, 0), game("2", "B", "A", 3, 0), game("3", "A", "B", 2, 2)]
    assert final_winner(series) == ("B", "A")  # level on wins (1-1), B ahead on goals
    assert final_winner(series[:1] + [game("2", "B", "A", 1, 0)]) is None  # level on both
    bronze = [game("1", "A", "C", 3, 1), game("1", "B", "D", 1, 2), game("2", "A", "D", 4, 0), game("3", "C", "B", 5, 0)]
    assert final_winner(bronze) == ("A", "D")  # C-B is the bronze match: both lost their semifinals
    assert final_winner([]) is None and final_winner([game("1", None, None, 1, 0)]) is None


def test_match_team():
    shl = {"1": "Skellefteå", "2": "AIK", "3": "HV71", "4": "Luleå/MSSK", "5": "Malmö", "6": "Linköping"}
    assert match_team("Skellefteå AIK", shl) == "1" and match_team("AIK", shl) == "2" and match_team("AIK IF", shl) == "2"
    assert match_team("HV 71", shl) == "3" and match_team("Luleå HF", shl) == "4" and match_team("IF Malmö Redhawks", shl) == "5"
    assert match_team("Linköpings HC", shl) == "6" and match_team("Ormsta HC", shl) is None


def test_match_goalies():
    g = lambda name, team, gpi, mip, ranked=True: {"name": name, "team": team, "gpi": gpi, "mip": mip, "ranked": ranked}
    site = [{"id": 1, "player_name": "Viktorie Švejdová", "team_code": "SDE", "gpi": 13},
            {"id": 2, "player_name": "Eveliina Mäkinen", "team_code": "LHC", "gpi": 27},  # Suonpää at Swehockey
            {"id": 3, "player_name": "Amanda Johansson", "team_code": "BIF", "gpi": 6},   # one site row, two Swehockey teams
            {"id": 4, "player_name": "Nobody Here", "team_code": "LHC", "gpi": 3}]
    swe = [g("Viktorie Svejdova", "SDE HF", 13, 700), g("Eveliina Suonpää", "Linköping HC", 27, 1500),
           g("Amanda Johansson", "Brynäs IF", 2, 100, False), g("Amanda Johansson", "Leksands IF", 4, 200, False)]
    code = {"SDE HF": "SDE", "Linköping HC": "LHC", "Brynäs IF": "BIF", "Leksands IF": "LIF"}.get
    assert swehockey.match_goalies(site, swe, code) == {1: (700, True), 2: (1500, True), 3: (300, False)}


def test_names_and_codes():
    assert swehockey.flip_name("Holopainen, Elisa") == "Elisa Holopainen" and swehockey.flip_name("Pelé") == "Pelé"
    assert swehockey.flip_name("Mäkinen, Eveliina**") == "Eveliina Mäkinen"
    assert swehockey.season_name("2011-12") == "2011/2012" and swehockey.mip_seconds("00:00") == 0 and swehockey.mip_seconds("N/A") is None
    players = [{"team": "Frölunda HC", "name": "A"}, {"team": "Frölunda HC", "name": "B"}, {"team": "HV 71", "name": "C"}]
    site = [{"player_name": "A", "team_code": "FHC"}, {"player_name": "B", "team_code": "FHC"},
            {"player_name": "C", "team_code": "HV71"}, {"player_name": "C", "team_code": "LHF"}]  # C was traded: no vote
    assert swehockey.learn_codes(players, site) == {"Frölunda HC": "FHC"}
    assert swehockey.series_ids([("0", "-- select --"), ("/ScheduleAndResults/Overview/12267", "Play Out SHL"),
                                 ("/ScheduleAndResults/Overview/12266", "SM slutspel"), ("/ScheduleAndResults/Overview/11450", "SHL")]) \
        == {"regular": 11450, "playoff": 12266}
