import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import swehockey
from models import CupTie, Fixture, GameRecord, Standing
from swehockey import GoalieMatcher, SweGoalie, SweSkater, TeamCodes

row = lambda *cells: "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
SKATER = row(1, 42, "Vainikka, Viivi", "RW", 36, 11, 29, 40, 4, 36, 21, 15, 1, 4, 0, 126, "8.73", 89, 46, 135, "65.93")
GOALIES = [row(1, 29, "Peslarova, Klara", 36, 36, 23, "1331:28", 42, 461, 503, "91.65", "1.89", 1, 17, 5),
           row(2, 31, "Backup, Bea", 36, 30, 5, "100:00", 20, 95, 115, "82.61", "12.00", 0, 1, 4)]


def test_players_by_team():
    page = ('<a id="Brynäs IF"> </a><table>' + row("Rk", "No", "Name") + SKATER + "".join(GOALIES) + "</table>"
            '<a id="HV 71"> </a><table>' + row(1, 1, "Solo, Sam", 36, 36, 36, "2200:00", 90, 900, 990, "90.91", "2.45", 2, 20, 16) + "</table>")
    skaters, goalies = swehockey.players_by_team(page)
    assert skaters == [SweSkater("Brynäs IF", "Viivi Vainikka", gp=36, tp=40, g=11, a=29, pim=4, gwg=1, ppg=4, sog=126, plus=36, minus=21, plus_minus=15)]
    assert [(g.team, g.name, g.gp, g.gpi, g.mip) for g in goalies] == [
        ("Brynäs IF", "Klara Peslarova", 36, 23, 79888), ("Brynäs IF", "Bea Backup", 30, 5, 6000), ("HV 71", "Sam Solo", 36, 36, 132000)]
    # Over 40% of the team's minutes is ranked; Backup has 6000 of 85888 seconds.
    assert [(g.name, g.ranked) for g in swehockey.mark_ranked(goalies)] == [("Klara Peslarova", True), ("Bea Backup", False), ("Sam Solo", True)]


def test_players_by_team_reads_the_older_layout_with_gtg_and_ties():
    skater = row(1, 14, "Gråhns, Stefan", "CE", 39, 14, 21, 35, 100, 26, 28, -2, 1, 1, 5, 0, 137, "10.22", 24, 43, 67, "35.82")
    goalie = row(1, 1, "Lindberg, Alexander", 45, 40, 38, "2300:10", 90, 900, 990, "90.91", "2.35", 2, 20, 3, 15)
    skaters, goalies = swehockey.players_by_team('<a id="Rögle BK"> </a><table>' + skater + goalie + "</table>")
    assert [(s.name, s.gp, s.tp, s.ppg) for s in skaters] == [("Stefan Gråhns", 39, 35, 5)]
    assert [(g.name, g.gpi, g.w, g.l, g.mip) for g in goalies] == [("Alexander Lindberg", 38, 20, 15, 138010)]


def test_players_by_team_reads_the_short_skater_layout_of_ndhl():
    skater = row(1, 26, "Koka, Iveta", "LW", 18, 17, 21, 38, 10, 1, 1, 0)
    skaters, _ = swehockey.players_by_team('<a id="AIK"> </a><table>' + skater + "</table>")
    assert skaters == [SweSkater("AIK", "Iveta Koka", gp=18, tp=38, g=17, a=21, pim=10, gwg=1, ppg=1)]


def test_standings_skip_spacers_and_stop_before_home_table():
    head = row("RK", "Team", "GP", "W", "T", "L", "GF:GA (GD)", "GD", "TP", "OTW", "OTL", "GWSW", "GWSL")
    page = ("<table>" + row("Standings") + head + row(1, "Brynäs IF", 28, 22, 5, 1, "101:36 (65)", 65, 72, 0, 3, 1, 1) + row("")
            + row(2, "MODO Hockey", 28, 18, 4, 6, "75:47 (28)", 28, 61, 2, 0, 1, 1) + row("Home") + head
            + row(1, "Brynäs IF", 14, 12, 1, 1, "53:16 (37)", 37, 37, 0, 1, 0, 0) + "</table>")
    assert swehockey.standings(page) == [
        Standing("Brynäs IF", "", 1, gp=28, w=22, l=1, otw=1, otl=4, gf=101, ga=36, pts=72),
        Standing("MODO Hockey", "", 2, gp=28, w=18, l=6, otw=3, otl=1, gf=75, ga=47, pts=61)]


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


def test_goalie_matcher():
    g = lambda name, team, gpi, mip, ranked=True: SweGoalie(team, name, gpi=gpi, mip=mip, ranked=ranked)
    site = [{"id": 1, "player_name": "Viktorie Švejdová", "team_code": "SDE", "gpi": 13},
            {"id": 2, "player_name": "Eveliina Mäkinen", "team_code": "LHC", "gpi": 27},  # Suonpää at Swehockey
            {"id": 3, "player_name": "Amanda Johansson", "team_code": "BIF", "gpi": 6},   # one site row, two Swehockey teams
            {"id": 4, "player_name": "Nobody Here", "team_code": "LHC", "gpi": 3}]
    swe = [g("Viktorie Svejdova", "SDE HF", 13, 700), g("Eveliina Suonpää", "Linköping HC", 27, 1500),
           g("Amanda Johansson", "Brynäs IF", 2, 100, False), g("Amanda Johansson", "Leksands IF", 4, 200, False)]
    codes = TeamCodes({"SDE HF": "SDE", "Linköping HC": "LHC", "Brynäs IF": "BIF", "Leksands IF": "LIF"})
    assert GoalieMatcher(swe, codes).match(site) == {1: (700, True), 2: (1500, True), 3: (300, False)}


def test_names_and_codes():
    assert swehockey.flip_name("Holopainen, Elisa") == "Elisa Holopainen" and swehockey.flip_name("Pelé") == "Pelé"
    assert swehockey.flip_name("Mäkinen, Eveliina**") == "Eveliina Mäkinen"
    assert swehockey.season_name("2011-12") == "2011/2012" and swehockey.mip_seconds("00:00") == 0 and swehockey.mip_seconds("N/A") is None
    players = [SweSkater("Frölunda HC", "A"), SweSkater("Frölunda HC", "B"), SweSkater("HV 71", "C")]
    site = [{"player_name": "A", "team_code": "FHC"}, {"player_name": "B", "team_code": "FHC"},
            {"player_name": "C", "team_code": "HV71"}, {"player_name": "C", "team_code": "LHF"}]  # C was traded: no vote
    codes = TeamCodes()
    codes.learn(players, site)
    assert codes("Frölunda HC") == "FHC" and codes("HV 71") == "HV 71"  # unknown club keeps Swehockey's name as its code
    assert swehockey.series_ids([("0", "-- select --"), ("/ScheduleAndResults/Overview/12267", "Play Out SHL"),
                                 ("/ScheduleAndResults/Overview/12266", "SM slutspel"), ("/ScheduleAndResults/Overview/11450", "SHL")]) \
        == {"regular": 11450, "playoff": 12266}


def test_schedule_reads_played_games_with_venue_and_attendance():
    played = ('<tr><td class="d-none">2026-10-08</td><td><bold>2026-10-08</bold><br />19:00</td><td><span title="80001021">19:00</span></td>'
              '<td>MoDo Hockey - Djurgårdens IF</td><td><a href="javascript:openonlinewindow(\'/Game/Events/1110711\',\'\')">2 - 5</a></td>'
              '<td> (0-2, 2-1, 0-2) </td><td style="text-align: right">176</td><td>Hägglunds Arena </td></tr>')
    upcoming = '<tr><td>2026-10-09</td><td>18:00</td><td>Brynäs IF - SDE HF</td><td> </td><td> </td><td> </td><td>Monitor ERP Arena</td></tr>'
    games = swehockey.schedule("<table>" + row("Date", "Time") + played + upcoming + "</table>")
    assert games == [GameRecord("swe:1110711", "2026-10-08", home_name="MoDo Hockey", away_name="Djurgårdens IF", home_goals=2, away_goals=5,
                                venue="Hägglunds Arena", attendance=176)]


def test_fixtures_are_every_game_row_with_a_time_the_played_ones_with_their_score():
    played = ('<tr><td>2026-10-08</td><td>19:00</td><td>MoDo Hockey - Djurgårdens IF</td><td><a href="javascript:openonlinewindow(\'/Game/Events/1\',\'\')">2&#160;-&#160;5</a></td>'
              '<td> (0-2, 2-1, 0-2) </td><td>176</td><td>Hägglunds Arena </td></tr>')
    upcoming = '<tr><td>2026-10-09</td><td>18:00</td><td>Brynäs IF - SDE HF</td><td> </td><td> </td><td> </td><td>Monitor ERP Arena</td></tr>'
    later = '<tr><td>20:00</td><td>Luleå HF - Rögle BK</td><td> </td><td>Coop Norrbotten Arena</td></tr>'  # the day's later game omits the date
    assert swehockey.fixtures("<table>" + row("Date", "Time") + played + upcoming + later + "</table>") == [
        Fixture("2026-10-08", "19:00", "MoDo Hockey", "Djurgårdens IF", "Hägglunds Arena", 2, 5, "live"),
        Fixture("2026-10-09", "18:00", "Brynäs IF", "SDE HF", "Monitor ERP Arena"),
        Fixture("2026-10-09", "20:00", "Luleå HF", "Rögle BK", "Coop Norrbotten Arena")]


def test_fixtures_with_the_time_00_00_have_no_start_time_yet():
    tr = "<tr><td>2027-03-08</td><td>00:00</td><td>PL. 10 HockeyAllsvenskan - PL. 7 HockeyAllsvenskan</td><td> </td><td> </td><td> </td><td> </td></tr>"
    assert swehockey.fixtures("<table>" + tr + "</table>") == [Fixture("2027-03-08", None, "PL. 10 HockeyAllsvenskan", "PL. 7 HockeyAllsvenskan")]


def test_fixtures_read_a_date_and_time_in_one_cell_and_drop_the_group_column():
    head = "<tr><th>Round</th><th>Date</th><th>Game</th><th>Result</th><th>Venue</th><th>Group</th></tr>"
    tr = "<tr><td>5</td><td>2026-12-27 16:00</td><td>Bodens HF - Piteå HC</td><td> </td><td>HIVE Arena</td><td>Hockeyettan Norra</td></tr>"
    assert swehockey.fixtures("<table>" + head + tr + "</table>") == [Fixture("2026-12-27", "16:00", "Bodens HF", "Piteå HC", "HIVE Arena")]


def test_schedule_gives_a_game_without_a_date_cell_the_date_of_the_day_s_first_row():
    game = lambda i, teams, extra="": (f"<tr>{extra}<td>19:00</td><td>{teams}</td><td><a href=\"javascript:openonlinewindow('/Game/Events/{i}','')\">2 - 1</a></td>"
                                       "<td> (1-0, 1-1, 0-0) </td><td>500</td><td>Arena</td></tr>")
    page = "<table>" + game(1, "A - B", "<td>2021-09-29</td><td>2021-09-29 19:00</td>") + game(2, "C - D") + game(3, "E - F", "<td>2021-09-30</td>") + "</table>"
    assert [(g.game_uuid, g.played_on) for g in swehockey.schedule(page)] == [("swe:1", "2021-09-29"), ("swe:2", "2021-09-29"), ("swe:3", "2021-09-30")]


def test_schedule_reads_the_older_layout_with_time_in_the_date_cell_and_a_round_label():
    tr = ('<tr><td>1</td><td><span title="80002001">2018-03-14 14:00</span></td><td>Brynäs IF - Luleå HF<br /><i>Kvartsfinal 1</i></td>'
          '<td><a href="javascript:openonlinewindow(\'/Game/Events/390781\',\'\')">1&#160;-&#160;8</a></td><td> (1-3, 0-3, 0-2) </td><td>201</td><td>Gavlerinken Arena</td></tr>')
    assert swehockey.schedule("<table>" + tr + "</table>") == [GameRecord("swe:390781", "2018-03-14", home_name="Brynäs IF", away_name="Luleå HF", home_goals=1,
                                                                        away_goals=8, venue="Gavlerinken Arena", attendance=201)]


def test_schedule_with_a_group_column_takes_the_venue_not_the_group():
    # Hockeyettan's schedule covers both groups in one table and ends with a Group column (after Venue)
    head = "<tr><th>Round</th><th>Date</th><th>Game</th><th>Result</th><th></th><th>Spectators</th><th>Venue</th><th>Group</th></tr>"
    tr = ('<tr><td>24</td><td><span title="90256234">2026-09-23 19:00</span></td><td>Nyköpings SK - Hanvikens SK</td>'
          '<td><a href="javascript:openonlinewindow(\'/Game/Events/1113367\',\'\')">2 - 0</a></td><td> (2-0, 0-0, 0-0) </td><td>665</td>'
          '<td>Stora Hallen</td><td>Hockeyettan Södra</td></tr>')
    assert swehockey.schedule("<table>" + head + tr + "</table>") == [GameRecord("swe:1113367", "2026-09-23", home_name="Nyköpings SK",
        away_name="Hanvikens SK", home_goals=2, away_goals=0, venue="Stora Hallen", attendance=665)]


def test_league_seasons_reads_each_seasons_series_menu_and_keeps_seasons_with_a_regular_series():
    from models import SWE_LEAGUES

    def menu(*options):
        return "<select>" + "".join(f'<option value="{v}">{t}</option>' for v, t in options) + "</select>"

    class Pages(swehockey.Swehockey):
        pages = {
            "/ScheduleAndResults/Overview/20958": menu(("/ScheduleAndResults/Overview/20958", "2026-27"), ("/ScheduleAndResults/Overview/19820", "2025-26"),
                                                       ("/ScheduleAndResults/Overview/1", "2000-01"), ("-1", "Cups")) + menu(("0", "-- select --")),
            "/ScheduleAndResults/Overview/19820": menu(("/ScheduleAndResults/Overview/19820", "2025-26")) + menu(
                ("0", "-- select --"), ("/ScheduleAndResults/Overview/19820", "Dam HockeyAllsvenskan Norra"), ("/ScheduleAndResults/Overview/19821", "Dam HockeyAllsvenskan Södra")),
            "/ScheduleAndResults/Overview/1": menu(("/ScheduleAndResults/Overview/1", "2000-01")) + menu(("0", "-- select --"), ("/ScheduleAndResults/Overview/2", "Division 1")),
        }
        fetched: list = []

        def get(self, path):
            self.fetched.append(path)
            return self.pages[path]

    s = Pages(delay=0)
    found = s.league_seasons(SWE_LEAGUES["ndhl_norra"], skip={"2026/2027"})
    assert found == {"2025/2026": {"regular": 19820, "playoff": None, "series": [(19820, "Dam HockeyAllsvenskan Norra"), (19821, "Dam HockeyAllsvenskan Södra")]}}  # 2000/01 has no matching series; the skipped season is not fetched
    assert "/ScheduleAndResults/Overview/20958" in s.fetched and s.fetched.count("/ScheduleAndResults/Overview/20958") == 1


def test_a_two_group_league_reads_only_the_seasons_from_its_since_season_that_have_both_groups():
    from models import SWE_LEAGUES

    def menu(*options):
        return "<select>" + "".join(f'<option value="{v}">{t}</option>' for v, t in options) + "</select>"

    o = lambda i: f"/ScheduleAndResults/Overview/{i}"
    seasons = menu((o(21043), "2023-24"), (o(20000), "2022-23"), (o(18000), "2021-22"), (o(19000), "2013-14"))
    both = lambda n, s: menu((o(n), "x")) + menu(("0", "-- select --"), (o(n), "Hockeyettan Norra"), (o(s), "Hockeyettan Södra"))

    class Pages(swehockey.Swehockey):
        pages = {o(21043): seasons + both(21043, 21044)[len(menu((o(1), "x"))):], o(20000): menu((o(20000), "x")) + menu(("0", "-- select --"), (o(20000), "Hockeyettan Norra")),
                 o(18000): both(18000, 18001), o(19000): both(19000, 19001)}

        def get(self, path):
            return self.pages[path]

    assert list(Pages(delay=0).league_seasons(SWE_LEAGUES["hockeyettan"])) == ["2023/2024", "2021/2022"]  # 2022/23 has no Södra, 2013/14 is before since


DISTRICT = """<div class="row"><div class="col-4"><a href="/District/Blekinge/KarlskronaHK/ScheduleAndResults/Schedule/21041">
<figure style="min-height:100px"><img class="figure-img" style="max-width:150px" src="https://blob.api.swehockey.net/blob/a8aedf24.png" />
<figcaption class="figure-caption">
  J&#xE4;msh&#xF6;g Saints Hockeyclub
</figcaption></figure></a></div>
<div class="col-4"><figure><img src="https://blob.api.swehockey.net/blob/b2.png" /><figcaption class="figure-caption">Karlskrona HK</figcaption></figure></div></div>"""


def test_district_clubs_reads_each_clubs_logo_and_name():
    assert swehockey.district_clubs(DISTRICT) == [("Jämshög Saints Hockeyclub", "https://blob.api.swehockey.net/blob/a8aedf24.png"),
                                                  ("Karlskrona HK", "https://blob.api.swehockey.net/blob/b2.png")]


def test_clubs_are_read_from_every_district_and_tagged_with_region_and_landskap():
    class Pages(swehockey.Swehockey):
        def __init__(self):
            self.asked = []

        def get(self, path):
            self.asked.append(path)
            return DISTRICT
    swe = Pages()
    clubs = swe.clubs()
    assert len(swe.asked) == 22 and swe.asked[0] == "/District/Blekinge"
    assert (clubs[0].name, clubs[0].region, clubs[0].landskap) == ("Jämshög Saints Hockeyclub", "Region Syd", "Blekinge")
    assert {c.region for c in clubs} == {"Region Syd", "Region Väst", "Region Öst", "Region Norr"}


CUP = """<h2>Overview</h2><table><tr><td class="tdSubTitle">Bracket</td></tr></table><h2>Schedule and Results</h2>
<tr><td colspan="5" class="tdSubTitle">Quarterfinals</td></tr>
<tr><td class="tdHeader " colspan="2"><b>
  Quarterfinal 1 (QF1)
</b></td><td class="tdHeader" colspan="2"><i>
  (Best of 5 games)
</i></td></tr><tr><td class="tdOdd cupGameTeams" colspan="2">
  <strong>Kalix HC</strong> - Falu IF</td><td class="tdOdd" style="padding-left: 8px;"><b>2 - 1</b></td><td class="tdOdd"> </td></tr>
<tr><td class="tdOdd" colspan="2">a game row</td></tr>
<tr><td colspan="5" class="tdSubTitle">Finals</td></tr>
<tr><td class="tdHeader " colspan="2"><b> Final </b></td><td class="tdHeader" colspan="2"><i /></td></tr><tr><td class="tdNormal cupGameTeams" colspan="2">
  Rk #1 in Hockeyettan Norra
  -
  Winner of QF1</td><td class="tdNormal"><b> </b></td><td class="tdNormal"> </td></tr>"""


def test_cup_ties_reads_each_round_of_a_series_overviews_playoff_tree_with_teams_or_what_they_wait_for():
    assert swehockey.cup_ties(CUP) == [CupTie("Quarterfinals", "Quarterfinal 1 (QF1)", "Kalix HC", "Falu IF", "2 - 1"),
                                       CupTie("Finals", "Final", "Rk #1 in Hockeyettan Norra", "Winner of QF1", "")]
    assert swehockey.cup_ties("<h2>Overview</h2><h2>Schedule and Results</h2><tr><td class=\"tdSubTitle\">Games</td></tr>") == []  # a series with a table has no tree


def roster_page(*teams):
    head = row("No", "Name", "Birthdate", "Position")
    return "".join(f'<a id="{t}"> </a><table>' + head + "".join(row(no, f"<strong>{n}</strong>", b, p) for no, n, b, p in rs) + "</table>" for t, rs in teams)


def test_roster_reads_name_birthdate_and_shirt_number():
    page = roster_page(("Brynäs", [(21, "Nilsson, Stefan", "1965-03-01", "CE")]), ("DIF", [(5, "Nilsson, Stefan", "1971-07-09", "LD")]))
    assert swehockey.roster(page) == [swehockey.RosterEntry("Stefan Nilsson", "1965-03-01", 21), swehockey.RosterEntry("Stefan Nilsson", "1971-07-09", 5)]


def test_birthdates_are_attached_by_name_and_told_apart_by_shirt_number_else_left_empty():
    r = swehockey.RosterEntry
    roster = [r("Ann Ek", "1990-01-01", 7), r("Stefan Nilsson", "1965-03-01", 21), r("Stefan Nilsson", "1971-07-09", 5), r("Stefan Nilsson", "1971-07-09", 5),
              r("Åsa Öst", "1980-02-02", 1), r("Bo Ek", "1990-01-01", 3), r("Bo Ek", "1991-01-01", 3)]
    sk = lambda name, no: SweSkater("X", name, no=no)
    got = swehockey.attach_born([sk("Ann Ek", 7), sk("Stefan Nilsson", 5), sk("Stefan Nilsson", 21), sk("Stefan Nilsson", 99), sk("Asa Ost", 1),
                                 sk("Bo Ek", 3), sk("Nobody", 1)], roster)
    # the same man listed twice (a traded player) is not a namesake; two with one number, or none matching, stay unknown
    assert [g.born for g in got] == ["1990-01-01", "1971-07-09", "1965-03-01", None, "1980-02-02", None, None]
