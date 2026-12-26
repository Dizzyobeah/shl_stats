import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import pytest

from models import LEAGUES, ClubInfo, sm_league, Game, GameRecord, Goalie, GoalieGame, PlayerProfile, SeasonCatalog, SeasonIds, Skater, SkaterGame, Standing, TeamSeason, hundredths, mmss_to_seconds
from swehockey import SweGoalie, SweSkater


def test_league_registry_and_api_url():
    assert set(LEAGUES) == {"shl", "sdhl"}
    assert LEAGUES["shl"].api == "https://www.shl.se/api/statistics-v2"
    assert LEAGUES["sdhl"].provider == "impleo" and not LEAGUES["sdhl"].has_games and not LEAGUES["sdhl"].has_hits


def test_club_id_is_stable_per_league():
    info = {"teamId": 7, "teamInfo": {"teamUuid": "u-1"}}
    assert LEAGUES["shl"].club_id(info) == "7" and LEAGUES["sdhl"].club_id(info) == "u-1"


def test_league_is_immutable():
    with pytest.raises(Exception):
        LEAGUES["shl"].key = "x"


def test_game_named_and_margin():
    g = Game("2026-03-01", "A", "B", 3, 1)
    assert g.named and g.margin("A") == 2 and g.margin("B") == -2
    assert not Game("d", None, "B", 1, 0).named and not Game("d", "A", "A", 1, 0).named


def test_game_from_site_reads_the_games_module_keys():
    g = Game.from_site({"startDateTime": "d", "homeTeamName": "A", "awayTeamName": "B", "homeTeamResult": 2, "awayTeamResult": 5})
    assert g == Game("d", "A", "B", 2, 5)


def test_season_catalog_merges_game_types_and_falls_back_to_playoff_state():
    c = SeasonCatalog()
    c.add("2000/2001", "regular", "r1", "closed")
    c.add("2000/2001", "playoff", "p1", "closed")
    c.add("2013/2014", "playoff", "p2", "closed")     # known only from its playoffs
    c.add("1999/2000", "qualification", "q", "closed")  # neither: dropped
    assert c.seasons() == [SeasonIds("2000/2001", "r1", "closed", "p1", "closed"), SeasonIds("2013/2014", None, "closed", "p2", "closed")]


def test_standing_from_api():
    x = {"info": {"code": " LHC ", "teamId": 3, "teamInfo": {"teamUuid": "u", "teamMedia": "http://logo"}}, "Rank": 1, "GP": 52, "W": 30,
         "OTW": 2, "L": 10, "OTL": 4, "G": 150, "GA": 100, "Points": 98}
    s = Standing.from_api(LEAGUES["shl"], x)
    assert (s.team, s.team_id, s.logo, s.rank, s.pts, s.team_uuid) == ("LHC", "3", "http://logo", 1, 98, "u")


def test_stat_columns_come_from_the_fields():
    assert Skater.columns()[:2] == ("player_name", "team_code") and "toi_seconds" in Skater.columns() and "valid_ranking" not in Skater.columns()
    assert "valid_ranking" in Goalie.columns() and Goalie.TABLE == "goalie_stat"


def test_skater_from_api_blanks_sdhl_hits_and_blocks():
    x = {"info": {"uuid": "u", "fullName": " Ann ", "team": {"code": "AAA"}}, "GP": 1, "TP": 2, "G": 1, "A": 1, "PIM": 0, "GWG": 0, "PPG": 0, "SOG": 3,
         "Hits": 5, "BkS": 6, "Plus": 1, "Minus": 0, "PlusMinus": 1, "TOI_GP": "18:58"}
    shl, sdhl = Skater.from_api(LEAGUES["shl"], x), Skater.from_api(LEAGUES["sdhl"], x)
    assert (shl.player_name, shl.hits, shl.bks, shl.toi_seconds) == ("Ann", 5, 6, 1138)
    assert (sdhl.hits, sdhl.bks) == (None, None)


def test_goalie_from_api_and_flag():
    x = {"info": {"uuid": "g", "fullName": "Gus", "teamCode": "BBB"}, "GP": 3, "GPI": 3, "SVS": 70, "GA": 10, "W": 1, "T": 0, "L": 2, "SO": 0,
         "MIP": "60:00", "ValidRanking": True}
    g = Goalie.from_api(LEAGUES["shl"], x)
    assert (g.team_code, g.mip_seconds, g.valid_ranking) == ("BBB", 3600, True)
    assert Goalie.from_api(LEAGUES["sdhl"], {**x, "ValidRanking": None}).valid_ranking is False


def test_stats_from_swehockey_use_the_site_team_code():
    sk = Skater.from_swehockey(SweSkater("Alpha HC", "Ann", gp=5, tp=3, g=1, a=2, sog=9, plus=1, plus_minus=1), "ALP")
    assert (sk.team_code, sk.player_name, sk.player_uuid, sk.hits, sk.tp) == ("ALP", "Ann", None, None, 3)
    gk = Goalie.from_swehockey(SweGoalie("Alpha HC", "Gus", gp=5, gpi=4, svs=90, ga=10, w=2, l=2, so=1, mip=7200, ranked=True), "ALP")
    assert (gk.mip_seconds, gk.valid_ranking, gk.t) == (7200, True, None)


def test_mmss_to_seconds():
    assert mmss_to_seconds("18:58") == 1138 and mmss_to_seconds(None) is None and mmss_to_seconds("x") is None


SRCSET = "https://cdn/p.png?w=160&s=a 160w,\nhttps://cdn/p.png?w=320&s=b 320w,\nhttps://cdn/p.png?w=1920&s=c 1920w"


def test_player_profile_from_api_picks_a_320_wide_portrait():
    x = {"uuid": "u", "fullName": "Oscar Lindberg", "birthDate": "1991-10-29", "nationality": "SE", "positionCode": "CE", "shoots": "-",
         "height": {"value": 183, "format": "cm"}, "weight": {"value": 88, "format": "kg"}, "media": {"url": "https://cdn/p.png?w=1920&s=c", "srcset": SRCSET}}
    p = PlayerProfile.from_api(x)
    assert (p.player_uuid, p.full_name, p.position, p.height_cm, p.weight_kg) == ("u", "Oscar Lindberg", "CE", 183, 88)
    assert p.photo_url == "https://cdn/p.png?w=320&s=b"


def test_player_profile_without_portrait_or_measures():
    p = PlayerProfile.from_api({"uuid": "u", "fullName": "Ann", "media": None})
    assert p.photo_url is None and p.height_cm is None and p.birth_date is None
    only = PlayerProfile.from_api({"uuid": "u", "fullName": "Ann", "media": {"url": "https://cdn/only.png", "srcset": ""}})
    assert only.photo_url == "https://cdn/only.png"


def test_game_record_from_site_joins_the_games_stats_row_by_id():
    game = {"id": 7, "uuid": "g7", "homeTeamName": "Brynäs IF", "awayTeamName": None, "homeTeamUuid": "h", "awayTeamUuid": "a", "homeTeamResult": 3, "awayTeamResult": 4}
    row = {"DateTime": "2026-12-05", "GameScore": {"homeScore": 3, "awayScore": 4, "decidedIn": "OT"}, "Venue": "Arena", "Attendance": 8250, "info": {"gameId": 7}}
    r = GameRecord.from_site(game, row)
    assert (r.game_uuid, r.played_on, r.home_name, r.away_name, r.home_uuid, r.decided_in, r.venue, r.attendance) == ("g7", "2026-12-05", "Brynäs IF", None, "h", "ot", "Arena", 8250)
    assert (r.home_goals, r.away_goals, r.home_id, r.away_id) == (3, 4, None, None)
    assert GameRecord.from_site(game, {**row, "GameScore": {"homeScore": 3, "awayScore": 4, "decidedIn": ""}}).decided_in is None


def test_game_record_result_for_a_team():
    r = GameRecord("g", "2026-01-01", home_goals=3, away_goals=2, home_id="A", away_id="B", decided_in="ot")
    assert (r.result_for("A"), r.result_for("B")) == ("OTW", "OTL") and r.opponent_of("A") == "B" and r.is_home("A") and not r.is_home("B")
    assert GameRecord("g", "d", home_goals=1, away_goals=2, home_id="A", away_id="B").result_for("A") == "L"
    assert GameRecord("g", "d", home_goals=2, away_goals=1, home_id="A", away_id="B", decided_in="so").result_for("A") == "SOW"


LOG = {"Date": "2026-12-05", "Series": [{"language": "sv", "translation": "Grundserie"}, {"language": "en", "translation": "Regular season"}],
       "HomeTeam": "Skellefteå", "GuestTeam": "Frölunda ", "G": 0, "A": 1, "TP": 1, "PlusMinus": 1, "PIM": 0, "PPG": 0, "SHG": 0, "GWG": 0, "SOG": 4, "HITS": 2, "TOI": "23:28"}


def test_skater_game_from_log_row():
    g = SkaterGame.from_log("u", LOG)
    assert (g.player_uuid, g.played_on, g.home_team, g.away_team, g.stage, g.series) == ("u", "2026-12-05", "Skellefteå", "Frölunda", "regular", "Regular season")
    assert (g.g, g.a, g.tp, g.plus_minus, g.sog, g.hits, g.toi_seconds) == (0, 1, 1, 1, 4, 2, 1408)
    po = {**LOG, "Series": [{"language": "en", "translation": "Playoff"}]}
    assert SkaterGame.from_log("u", po).stage == "playoffs"


def test_goalie_game_from_log_row():
    row = {**LOG, "GP": 1, "GPI": 1, "GS": 1, "W": 0, "T": 0, "L": 1, "SO": 0, "GA": 3, "GAA": "3.10", "SOGA": 32, "SVS": 29, "SVSPerc": "90.63"}
    g = GoalieGame.from_log("u", row)
    assert (g.gs, g.ga, g.soga, g.svs, g.gaa, g.svs_pct, g.l) == (1, 3, 32, 29, 310, 9063, 1)  # rates in hundredths


def test_game_log_rows_carry_their_own_stage_so_only_league_and_season_prefix_the_insert():
    assert SkaterGame.insert_sql().startswith("INSERT INTO skater_game (league, season, player_uuid, played_on, home_team, away_team, stage, series,")
    assert GameRecord.insert_sql().startswith("INSERT INTO game (league, season, stage, game_uuid, played_on,")
    assert Skater.insert_sql().startswith("INSERT INTO player_stat (league, season, stage, player_name")


def test_skater_and_goalie_rows_carry_the_club_uuid_for_team_pages():
    x = {"info": {"uuid": "u", "fullName": "Ann", "team": {"code": "SKE", "uuid": "50e6-50e6DYeWM"}}, "GP": 1, "TP": 0, "G": 0, "A": 0, "PIM": 0,
         "GWG": 0, "PPG": 0, "SOG": 0, "Hits": 0, "BkS": 0, "Plus": 0, "Minus": 0, "PlusMinus": 0, "TOI_GP": "10:00"}
    assert Skater.from_api(LEAGUES["shl"], x).team_uuid == "50e6-50e6DYeWM"
    assert "team_uuid" in Skater.columns() and "team_uuid" in Goalie.columns()
    assert Skater.from_swehockey(SweSkater("Alpha HC", "Ann", gp=1, tp=1), "ALP").team_uuid is None


def test_team_season_reads_one_clubs_merged_row_of_the_team_tables():
    row = {"GP": 22, "G": 77, "SOG": 704, "SEff": "10.94", "SVS": 419, "SOGA": 480, "SVSPerc": "87.29", "PPG": 22, "PPOpp": 79, "PPPerc": "27.85",
           "FOW": 587, "FO": 1121, "FOPerc": "52.36", "PPGA": 13, "PKOpp": 69, "PKPerc": "81.16", "GPG": "3.50", "GAPG": "2.77", "Rank": 1}
    t = TeamSeason.from_row("2025/2026", "50e6-50e6DYeWM", row)
    assert (t.team_uuid, t.season, t.gf, t.sog, t.se_pct, t.svs, t.soga, t.svs_pct) == ("50e6-50e6DYeWM", "2025/2026", 77, 704, 1094, 419, 480, 8729)
    assert (t.pp_pct, t.pk_pct, t.pkopp, t.fo_pct, t.gpg, t.gapg) == (2785, 8116, 69, 5236, 350, 277)
    assert TeamSeason.from_row("2011/2012", "u", {"G": 5}).sog is None  # a table the site lacks leaves its fields empty
    assert TeamSeason.TABLE == "team_stat" and TeamSeason.PREFIX == ("league",)


CLUB = {"uuid": "50e6-50e6DYeWM", "ownerInstanceId": "saik1_saik", "publicUrl": "http://www.skellefteaaik.se/", "arenaName": "",
        "names": {"short": "Skellefteå", "long": "Skellefteå AIK"},
        "info": {"founded": "1921", "golds": "3 st (1978, 2013, 2014)", "finals": "8 st (1978, 2011, 2012, 2013, 2014, 2015, 2016, 2018)",
                 "address": "Skellefteå AIK, Skellefteå Kraft Arena, Mossgatan 27", "phone": "0910-79 20 00", "email": "info@skellefteaaik.se",
                 "chairman": "Kenneth Fahlgren", "manager": "Pea Israelsson", "accreditation": "Anna Hägglund", "twitter": "https://twitter.com/x"}}


def test_club_info_reads_the_club_page_fields_and_keeps_the_official_url_parts():
    c = ClubInfo.from_api(LEAGUES["shl"], CLUB)
    assert (c.team_uuid, c.founded, c.chairman, c.manager, c.phone, c.email) == ("50e6-50e6DYeWM", "1921", "Kenneth Fahlgren", "Pea Israelsson",
                                                                             "0910-79 20 00", "info@skellefteaaik.se")
    assert c.titles == "3 st (1978, 2013, 2014)" and c.finals.startswith("8 st") and c.website == "http://www.skellefteaaik.se/"
    assert c.arena is None and c.owner_instance_id == "saik1_saik"  # an empty arena name is stored as NULL
    assert ClubInfo.TABLE == "team_info" and "accreditation" not in ClubInfo.columns()  # the press contact is not stored


def test_rates_are_stored_as_whole_hundredths():
    assert hundredths("91.53") == 9153 and hundredths(3.1) == 310 and hundredths("2.00") == 200
    assert hundredths(None) is None and hundredths("") is None


def test_swehockey_only_leagues_pick_their_regular_season_series_by_name():
    from models import SWE_LEAGUES
    pick = lambda key, names: {s: SWE_LEAGUES[key].series(names)[s] for s in ("regular", "playoff")}
    menu = [("0", "-- select --"), ("/ScheduleAndResults/Overview/21041", "Hockeyettan"), ("/ScheduleAndResults/Overview/21043", "Hockeyettan Norra"),
            ("/ScheduleAndResults/Overview/21044", "Hockeyettan Södra"), ("/ScheduleAndResults/Overview/17355", "Hockeyettan Norra vår"),
            ("/ScheduleAndResults/Overview/12444", "ATG Hockeyettan Norra")]
    assert pick("hockeyettan", menu) == {"regular": 21043, "playoff": None}  # the first match; 'vår' (spring) and the parent are not it
    assert pick("hockeyettan_norra", menu)["regular"] == 21043 and pick("hockeyettan_sodra", menu)["regular"] == 21044
    ha = [("/x/18266", "HockeyAllsvenskan"), ("/x/19979", "Slutspel HockeyAllsvenskan"), ("/x/19978", "Play Out HockeyAllsvenskan")]
    assert pick("hockeyallsvenskan", ha) == {"regular": 18266, "playoff": 19979}
    ndhl = [("/x/19820", "Dam HockeyAllsvenskan Norra"), ("/x/19821", "Dam HockeyAllsvenskan Södra"), ("/x/19822", "Dam HockeyAllsvenskan Slutspel")]
    assert pick("ndhl_norra", ndhl) == {"regular": 19820, "playoff": None} and pick("ndhl_sodra", ndhl)["regular"] == 19821
    assert pick("u19_norra", [("/x/20411", "U19 SM Slutspel")]) == {"regular": None, "playoff": None}  # 2025/26 had no league, only the playoffs


def test_every_league_has_a_label_and_a_title_for_the_pages():
    from models import SWE_LEAGUES
    assert len({lg.label for lg in SWE_LEAGUES.values()}) == len(SWE_LEAGUES) == 12
    assert all(k == lg.key and lg.title and lg.entry.startswith("/ScheduleAndResults/") for k, lg in SWE_LEAGUES.items())


def test_regions_list_the_22_districts_by_region():
    from models import REGIONS
    assert list(REGIONS) == ["Region Syd", "Region Väst", "Region Öst", "Region Norr"]
    assert [len(d) for d in REGIONS.values()] == [7, 6, 4, 5]
    assert REGIONS["Region Syd"]["Bohuslän-Dals"] == "BohuslanDals"


def test_hockeyallsvenskan_playoffs_are_found_under_every_name_the_menu_has_had():
    from models import SWE_LEAGUES
    pick = lambda names: SWE_LEAGUES["hockeyallsvenskan"].series([(f"/x/{i}", n) for i, n in enumerate(names, 1)])
    assert pick(["HockeyAllsvenskan", "Slutspel HockeyAllsvenskan", "Play Out HockeyAllsvenskan"])["playoff"] == 2
    assert pick(["Direktkval till SHL", "Play Off inför direktkval", "HockeyAllsvenskan", "HockeyAllsvenska finalen", "HA Slutspelsserien"])["playoff"] == 5
    assert pick(["Direktkval till SHL", "Play Off inför direktkval till SHL", "HockeyAllsvenskan", 'Final "HockeyAllsvensk Mästare"',
                 "Slutspel inför Direktkval till SHL"])["playoff"] == 5
    assert pick(["Kval till HockeyAllsvenskan", "PlayOff-serien", "HockeyAllsvenskan"])["playoff"] == 2
    assert pick(["HockeyAllsvenskan", "Playoff till Kvalserien", "Kval till HockeyAllsvenskan"]) ["playoff"] == 2
    assert pick(["HockeyAllsvenskan", "Kval till HockeyAllsvenskan"])["playoff"] is None  # 2005/06 had no playoff
    assert pick(["HockeyAllsvenskan", "Slutspel HockeyAllsvenskan"])["series"] == [(1, "HockeyAllsvenskan"), (2, "Slutspel HockeyAllsvenskan")]


def test_hockeyettan_slutspel_is_its_playoffs_and_play_out_its_play_out():
    from models import series_kind
    assert series_kind("Slutspel Hockeyettan") == "playoff"
    assert series_kind("Play Out Hockeyettan") == "playout"


def test_merged_hockeyettan_takes_norra_and_sodra_as_its_regular_season_and_slutspel_as_playoffs():
    from models import SWE_LEAGUES, series_kind
    merged = SWE_LEAGUES["hockeyettan"]
    assert merged.title.startswith("Hockeyettan")
    menu = [(f"/ScheduleAndResults/Overview/{i}", n) for i, n in enumerate(
        ["Hockeyettan Norra", "Hockeyettan Södra", "Play Out Hockeyettan", "Slutspel Hockeyettan"], 21043)]
    assert merged.series(menu)["playoff"] == 21046
    assert merged.regular.match("Hockeyettan Norra") and series_kind("Hockeyettan Södra") == "regular"  # Södra: read as a second regular series
    assert "playout" in merged.extra_kinds and "regular" in merged.extra_kinds
    assert merged.since == "2014/15" and series_kind("ATG Hockeyettan Södra") == "regular"  # older seasons are read too, where both groups played
    legacy = [lg for lg in SWE_LEAGUES.values() if lg.parent == "hockeyettan"]
    assert [lg.label for lg in legacy] == ["Hockeyettan Norra", "Hockeyettan Södra", "Hockeyettan Östra", "Hockeyettan Västra"]
    from models import extra_series
    assert extra_series([(1, "Hockeyettan Norra"), (2, "Hockeyettan Södra"), (3, "Hockeyettan Östra")], merged.extra_kinds, {1}) == {"regular": [2]}  # not Östra
    assert all(lg.since == "2014/15" and lg.regular.match(f"Hockeyettan {lg.label.split()[-1]}") for lg in legacy)


def test_merged_hockeyettan_reads_the_2024_25_slutspel_series_as_its_playoffs():
    from models import SWE_LEAGUES, series_kind
    merged = SWE_LEAGUES["hockeyettan"]
    menu = [(f"/ScheduleAndResults/Overview/{i}", n) for i, n in enumerate(
        ["Hockeyettan Norra", "Hockeyettan Södra", "Hockeyettan Slutspel Norra", "Hockeyettan Slutspel Södra", "Hockeyettan Slutspel Finalen"], 100)]
    assert merged.series(menu)["playoff"] == 102  # Slutspel Norra; Södra and the final are read as more playoff series (extra_kinds)
    assert [series_kind(n) for _, n in menu[2:]] == ["playoff"] * 3 and "playoff" in merged.extra_kinds


def test_series_kind_names_what_every_series_of_the_menu_is():
    from models import series_kind
    names = {"HockeyAllsvenskan": "regular", "Allsvenskan Norra": "regular", "Slutspel HockeyAllsvenskan": "playoff", "HA Slutspelsserien": "playoff",
             "Slutspelsserien": "playoff", "PlayOff-serien": "playoff", "Playoff till Kvalserien": "playoff", "Play Out HockeyAllsvenskan": "playout",
             "Play Out HA": "playout", "Direktkval till SHL": "direktkval", "Play Off inför direktkval": "direktkval_playoff",
             "Play Off inför direktkval till SHL": "direktkval_playoff", "Slutspel inför Direktkval till SHL": "direktkval_playoff",
             "HockeyAllsvenska finalen": "final", 'Final "HockeyAllsvensk Mästare"': "final", "Kval till HockeyAllsvenskan": "qualification",
             "Förkval till Kvalserien": "qualification", "Kvalserien Norra till Allsv.": "qualification", "Lag": "other"}
    assert {n: series_kind(n) for n in names} == names


def test_series_read_as_stages_of_their_own_are_grouped_by_kind_and_leave_out_the_ones_already_read():
    from models import SWE_LEAGUES, extra_series
    ha = SWE_LEAGUES["hockeyallsvenskan"]
    menu = [(1, "HockeyAllsvenskan"), (2, "Direktkval till SHL"), (3, "Play Off inför direktkval"), (4, "Slutspel inför Direktkval till SHL"),
            (5, "Play Out HockeyAllsvenskan"), (6, "Kval till HockeyAllsvenskan"), (7, "Förkval till Kvalserien"), (8, "HockeyAllsvenska finalen")]
    assert extra_series(menu, ha.extra_kinds, taken={1, 4}) == {"direktkval": [2], "direktkval_playoff": [3], "playout": [5],
                                                                "qualification": [6, 7], "final": [8]}
    assert set(ha.extra_kinds) == {"final", "direktkval", "direktkval_playoff", "playout", "qualification"}
    assert SWE_LEAGUES["ndhl_norra"].extra_kinds == ()  # Hockeyettan's qualifiers and playoffs stay unread (see the ponytail note)


def test_ndhl_and_u19_dam_are_merged_like_hockeyettan_with_their_groups_as_legacy_leagues():
    from models import SWE_LEAGUES, extra_series, series_kind
    for key, norra, sodra in (("ndhl", "Dam HockeyAllsvenskan Norra", "Dam HockeyAllsvenskan Södra"), ("u19", "U19 Dam Nationell Norra", "U19 Dam Nationell Södra")):
        lg = SWE_LEAGUES[key]
        assert lg.regular.match(norra) and not lg.regular.match(sodra) and "regular" in lg.extra_kinds and not lg.series_menu
        assert series_kind(sodra) == "regular" and extra_series([(1, norra), (2, sodra)], lg.extra_kinds, {1}) == {"regular": [2]}
        assert sorted(x.key for x in SWE_LEAGUES.values() if x.parent == key) == [f"{key}_norra", f"{key}_sodra"]
    assert SWE_LEAGUES["ndhl_sodra"].regular.match("NDHL Södra") and SWE_LEAGUES["ndhl"].regular.match("NDHL Norra")


def test_ndhl_reads_its_slutspel_as_playoffs_and_the_sdhl_qualifier_as_a_stage():
    from models import SWE_LEAGUES, series_kind
    nd = SWE_LEAGUES["ndhl"]
    menu = [(f"/x/{i}", n) for i, n in enumerate(["Dam HockeyAllsvenskan Norra", "Dam HockeyAllsvenskan Södra", "Dam HockeyAllsvenskan Slutspel"], 1)]
    assert nd.series(menu)["playoff"] == 3
    assert series_kind("NDHL Slutspel") == "playoff" and series_kind("U19 Dam Nationell Slutspel") == "playoff"
    assert all(series_kind(n) == "qualification" for n in ("Förkval & Play Off till SDHL", "Förkval inför play off till SDHL"))
    assert "qualification" in nd.extra_kinds and SWE_LEAGUES["u19"].playoff.match("U19 SM Slutspel")


def test_u19_playoffs_are_found_under_the_names_swehockey_has_used():
    from models import SWE_LEAGUES, series_kind
    menu = [(f"/x/{i}", n) for i, n in enumerate(["U19 Dam Nationell Norra", "U19 Dam Nationell Södra", "Damjuniorslutspelet Norr/Öst", "Damjuniorslutspelet (1-4 och 5-8)"], 1)]
    assert SWE_LEAGUES["u19"].series(menu)["playoff"] == 4 and series_kind("Damjuniorslutspelet (1-4 och 5-8)") == "playoff"


def test_the_zone_of_a_place_follows_the_rulebook_of_its_season():
    from models import zone_of
    assert [zone_of("shl", "2025/2026", r) for r in (1, 6, 7, 10, 11, 12, 13, 14)] == ["final", "final", "qualify", "qualify", None, None, "playout", "playout"]
    assert [zone_of("sdhl", "2025/2026", r) for r in (8, 9, 10)] == ["final", "playout", "playout"]
    assert [zone_of("hockeyettan", "2025/2026", r) for r in (6, 7, 18, 19, 20)] == ["final", "qualify", None, "playout", "playout"]
    assert [zone_of("ndhl", "2025/2026", r) for r in (4, 5)] == ["final", "playout"]


def test_a_season_before_the_rulebook_and_a_legacy_group_have_no_zones():
    from models import zone_of
    assert zone_of("shl", "2024/2025", 1) is None
    assert zone_of("hockeyettan_norra", "2025/2026", 1) is None
    assert zone_of("u19", "2025/2026", 1) is None


def test_sm_league_is_the_league_whose_final_a_clubs_titles_come_from_whatever_series_it_plays_in_now():
    assert [sm_league(k) for k in ("shl", "sdhl", "hockeyallsvenskan", "hockeyettan", "hockeyettan_norra", "ndhl", "ndhl_sodra")] == [
        "shl", "sdhl", "shl", "shl", "shl", "sdhl", "sdhl"]
    assert sm_league("u19") is None  # juniors have no SM final of their own here


def test_stat_rows_carry_the_birthdate_from_the_site_or_the_roster():
    x = {"info": {"uuid": "u", "fullName": "Ann", "birthDate": "1990-05-06", "team": {"code": "AAA"}}, "GP": 1, "TP": 2, "G": 1, "A": 1, "PIM": 0, "GWG": 0,
         "PPG": 0, "SOG": 3, "Hits": 5, "BkS": 6, "Plus": 1, "Minus": 0, "PlusMinus": 1, "TOI_GP": "18:58"}
    assert Skater.from_api(LEAGUES["shl"], x).born == "1990-05-06"
    x["info"]["birthDate"] = "N/A"   # old seasons
    assert Skater.from_api(LEAGUES["shl"], x).born is None
    assert Skater.from_swehockey(SweSkater("Alpha HC", "Ann", born="1990-05-06"), "ALP").born == "1990-05-06"
    assert Goalie.from_swehockey(SweGoalie("Alpha HC", "Gus", born="1980-01-02"), "ALP").born == "1980-01-02"
