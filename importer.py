"""Importer container: loads every SHL/Elitserien and SDHL season into Postgres (standings, logos, player and goalie stats for
the regular season and playoffs, SM champions), then refreshes the seasons in progress once a day, and picks up newly started seasons.
shl.se/sdhl.se are the primary source; stats.swehockey.se (swehockey.py) only fills seasons, stages and fields they lack.
The web container only reads the database. Run as `python importer.py`."""
import colorsys
import pathlib
import json
import re
import time
from collections import Counter

import requests

import db
import swehockey
from counts import final_winner, match_team

# The two leagues share one API shape, but their sites differ: shl.se uses the 'statnet' data provider, sdhl.se 'impleo'.
LEAGUES = {
    "shl": {"site": "https://www.shl.se", "provider": "statnet", "series": "SHL", "min_seasons": 40, "games": True},
    "sdhl": {"site": "https://www.sdhl.se", "provider": "impleo", "series": "SDHL", "min_seasons": 10, "games": False},  # impleo has no games module
}
# Finals that were stopped (COVID-19): SDHL's ended after one game. SHL 2019/20 played no playoffs, so it needs no entry.
NO_CHAMPION = {("sdhl", "2019/2020")}
HEADERS = {"User-Agent": "hockey-stats/0.1"}


def api(league: str) -> str:
    return f"{LEAGUES[league]['site']}/api/statistics-v2"


def club_id(league: str, info: dict) -> str:
    """The stable club key. SHL's teamId never changes; SDHL gives every club a new teamId each season, but its
    teamInfo.teamUuid stays the same across seasons (checked: Luleå/MSSK 2016/17 and 2026/27)."""
    return str(info["teamInfo"]["teamUuid"]) if league == "sdhl" else str(info["teamId"])


def fetch_standings(league: str, ssgt: str) -> list[dict]:
    r = requests.get(f"{api(league)}/league-standings", params={"ssgtUuid": ssgt}, timeout=30, headers=HEADERS)
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, dict):  # no table for this season: SDHL 2014/15 answers with []
        return []
    return [
        {"team": x["info"]["code"].strip(), "teamId": club_id(league, x["info"]), "logo": x["info"]["teamInfo"].get("teamMedia"),
         "rank": x["Rank"], "gp": x["GP"], "w": x["W"], "otw": x["OTW"], "l": x["L"], "otl": x["OTL"],
         "gf": x["G"], "ga": x["GA"], "pts": x["Points"]}
        for x in data["leagueStandings"]
    ]


def brand_colour(svg: str) -> str:
    """Highest-scoring saturated fill in the logo. ponytail: crude (occurrence-weighted, not area-weighted);
    hand-edit data/teams.json if a colour looks off — existing entries are never overwritten."""
    c: Counter = Counter()
    for h in re.findall(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-fA-F])", svg):
        h = h if len(h) == 6 else "".join(ch * 2 for ch in h)
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        _, l, s = colorsys.rgb_to_hls(r, g, b)
        if s > 0.35 and 0.15 < l < 0.8:
            c["#" + h.lower()] += s * (1 - abs(l - 0.4))  # favour strong, mid-dark colours over pale tints
    return c.most_common(1)[0][0] if c else "#7a869a"


MIME = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def save_standings(conn, league: str, season: str, rows: list[dict]) -> None:
    with conn.transaction():
        for r in rows:
            conn.execute("INSERT INTO team (team_id, logo_url) VALUES (%s, %s) ON CONFLICT (team_id) DO UPDATE SET logo_url = COALESCE(EXCLUDED.logo_url, team.logo_url)", (r["teamId"], r["logo"]))
            conn.execute(
                """INSERT INTO standing (league, season, team_id, team_name, rank, gp, w, otw, l, otl, gf, ga, pts)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (league, season, team_id) DO UPDATE SET team_name=EXCLUDED.team_name, rank=EXCLUDED.rank, gp=EXCLUDED.gp,
                   w=EXCLUDED.w, otw=EXCLUDED.otw, l=EXCLUDED.l, otl=EXCLUDED.otl, gf=EXCLUDED.gf, ga=EXCLUDED.ga, pts=EXCLUDED.pts""",
                (league, season, r["teamId"], r["team"], r["rank"], r["gp"], r["w"], r["otw"], r["l"], r["otl"], r["gf"], r["ga"], r["pts"]),
            )


def refresh_active(conn, league: str) -> str | None:
    """Re-fetch a league's season in progress. Returns its name, or None if there is none or the fetch failed."""
    s = conn.execute("SELECT name, ssgt FROM season WHERE league = %s AND state = 'active'", (league,)).fetchone()
    if s is None:
        return None
    try:
        save_standings(conn, league, s["name"], fetch_standings(league, s["ssgt"]))
    except requests.RequestException:
        return None
    return s["name"]


def fetch_logos(conn) -> None:
    """Download logos not yet stored. Teams keep their grey default colour if the logo isn't an SVG."""
    for t in conn.execute("SELECT team_id, logo_url FROM team WHERE logo IS NULL AND logo_url IS NOT NULL").fetchall():
        r = requests.get(t["logo_url"], timeout=30, headers=HEADERS)
        if not r.ok:
            continue
        ext = pathlib.PurePosixPath(t["logo_url"].split("?")[0]).suffix.lower()
        colour = brand_colour(r.text) if ext == ".svg" else "#7a869a"
        conn.execute("UPDATE team SET logo=%s, logo_mime=%s, colour=%s WHERE team_id=%s", (r.content, MIME.get(ext, "image/png"), colour, t["team_id"]))
        time.sleep(0.2)


PAGE = "https://www.shl.se/game-stats/standings/standings"


def parse_seasons(html: str) -> list[dict]:
    """The standings page embeds every season's ssgt in its window.__INITIAL_STATE__ script, a minified IIFE:
    `(function(a,b,..){...state:a,ssgtUuid:b...}(arg_a,arg_b,..))`. Zip params with args and read the season records.
    Returns season records (see _season) for SHL's regular seasons and playoffs."""
    script = next(m for m in re.findall(r"<script[^>]*>(.*?)</script>", html, re.S) if "ssgtUuid" in m and "__INITIAL_STATE__" in m)
    m = re.match(r"\s*window\.__INITIAL_STATE__=\(function\(([^)]*)\)\{", script)
    i = script.rfind("}(")
    args = script[i + 2:].rstrip().rstrip(";")[:-2]
    args = re.sub(r'(?<![\w"])(?:void 0|Array\(\d+\))', "null", args)
    env = dict(zip(m.group(1).split(","), json.loads("[" + args + "]")))
    w = r"([\w$]+)"  # minified names can contain $
    rec = re.compile(r"\{state:" + w + r",ssgtUuid:" + w + r",gameType:\{uuid:" + w + r",code:" + w + r",deleted:[\w$]+,name:[\w$]+\},season:\{uuid:" + w
                     + r",code:" + w + r",deleted:[\w$]+,name:" + w + r"\},series:\{uuid:" + w + r",code:" + w)
    out: dict = {}
    for g in rec.findall(script[m.end():i]):
        state, ssgt, _, game, _, _, name, _, series = (env.get(x, x) for x in g)
        if series == "SHL":
            _season(out, name, game, ssgt, state)
    return _seasons(out)


def _season(out: dict, name: str, game: str, ssgt: str, state: str) -> None:
    """Collect one season × game type record into {name: {name, ssgt, state, playoff_ssgt, playoff_state}}."""
    d = out.setdefault(name, {"name": name, "ssgt": None, "state": None, "playoff_ssgt": None, "playoff_state": None})
    if game == "regular":
        d["ssgt"], d["state"] = ssgt, state
    elif game == "playoff":
        d["playoff_ssgt"], d["playoff_state"] = ssgt, state


def _seasons(out: dict) -> list[dict]:
    """A season the site knows only from its playoffs (SDHL 2013/14, 2015/16) takes the playoffs' state."""
    return [d | {"state": d["state"] or d["playoff_state"]} for d in out.values() if d["ssgt"] or d["playoff_ssgt"]]


def layout_seasons(league: str) -> list[dict]:
    """Seasons (regular and playoff ids) from the API's layout-info (SDHL has no standings page to parse)."""
    r = requests.get(f"{api(league)}/layout-info", params={"statisticsType": "players", "currentLocale": "en"}, timeout=30, headers=HEADERS)
    r.raise_for_status()
    entries = next(x for x in r.json() if x["provider"] == LEAGUES[league]["provider"])["originalSeasonSeriesGameTypeTeams"]
    out: dict = {}
    for e in entries:
        if e["series"]["code"] == LEAGUES[league]["series"]:
            _season(out, e["season"]["name"], e["gameType"]["code"], e["ssgtUuid"], e["state"])
    return _seasons(out)


def discover_seasons(conn, league: str) -> None:
    """Add a league's seasons that appeared on its site. A season that was active and is now closed gets its final table
    fetched before it is marked closed. Never raises: on any failure the stored seasons are kept."""
    try:
        if league == "shl":
            active = conn.execute("SELECT ssgt FROM season WHERE league = 'shl' AND state = 'active'").fetchone()
            r = requests.get(PAGE, params={"count": 25, "state": "active", "ssgtUuid": active["ssgt"], "moduleType": "standings", "provider": "statnet"}, timeout=30, headers=HEADERS)
            r.raise_for_status()
            found = parse_seasons(r.text)
        else:
            found = layout_seasons(league)
        if len(found) < LEAGUES[league]["min_seasons"]:  # the page layout probably changed; don't trust a partial parse
            raise ValueError(f"{league}: only {len(found)} seasons parsed")
        known = {x["name"]: x for x in conn.execute("SELECT name, ssgt, state FROM season WHERE league = %s", (league,)).fetchall()}
        for f in found:
            k = known.get(f["name"])
            f = {**f, "league": league}
            if k is None:
                conn.execute("""INSERT INTO season (league, name, ssgt, state, playoff_ssgt, playoff_state)
                                VALUES (%(league)s, %(name)s, %(ssgt)s, %(state)s, %(playoff_ssgt)s, %(playoff_state)s)""", f)
                print("new season", league, f["name"], f["state"], flush=True)
                continue
            conn.execute("""UPDATE season SET ssgt = COALESCE(ssgt, %(ssgt)s), playoff_ssgt = COALESCE(%(playoff_ssgt)s, playoff_ssgt),
                            playoff_state = COALESCE(%(playoff_state)s, playoff_state) WHERE league = %(league)s AND name = %(name)s""", f)
            if k["state"] == "active" and f["state"] == "closed" and f["ssgt"]:
                save_standings(conn, league, f["name"], fetch_standings(league, f["ssgt"]))  # final table first, then close
                conn.execute("UPDATE season SET state = 'closed' WHERE league = %s AND name = %s", (league, f["name"]))
                print("closed season", league, f["name"], flush=True)
    except (requests.RequestException, ValueError, StopIteration, AttributeError, TypeError) as e:
        print(f"{league} season discovery failed, keeping stored seasons:", repr(e), flush=True)


def discover_swehockey(conn, league: str) -> None:
    """Store each season's Swehockey series ids, and add the seasons only Swehockey has (SDHL 2011/12, 2012/13: Riksserien).
    Seasons whose ids are both known are not fetched again. Never raises."""
    try:
        done = {r["name"] for r in conn.execute(
            "SELECT name FROM season WHERE league = %s AND swe_regular IS NOT NULL AND (swe_playoff IS NOT NULL OR state = 'closed')", (league,))}
        newest = conn.execute("SELECT max(name) AS m FROM season WHERE league = %s", (league,)).fetchone()["m"]
        for name, ids in swehockey.seasons(league, skip=done).items():
            if name < newest:  # a closed season the league site never had
                conn.execute("INSERT INTO season (league, name, state) VALUES (%s, %s, 'closed') ON CONFLICT DO NOTHING", (league, name))
            conn.execute("UPDATE season SET swe_regular = %s, swe_playoff = %s WHERE league = %s AND name = %s",
                         (ids["regular"], ids["playoff"], league, name))
    except (requests.RequestException, IndexError, ValueError) as e:
        print(f"{league} Swehockey season discovery failed:", repr(e), flush=True)


def league_teams(conn, league: str, season: str | None = None) -> dict[str, str]:
    """{team_id: latest name} of a league's clubs (only those of one season if given), for matching other sources' names."""
    rows = conn.execute("""SELECT DISTINCT ON (team_id) team_id, team_name FROM standing WHERE league = %s AND (%s::text IS NULL OR season = %s)
                           ORDER BY team_id, season DESC""", (league, season, season)).fetchall()
    return {r["team_id"]: r["team_name"] for r in rows}


def swehockey_standings(conn, league: str, season: str, series: int) -> list[dict]:
    """A season's table from Swehockey, with team ids matched to the league's known clubs; a club the league site never had
    gets the id 'swe:<name>' (grey, no logo). Shaped like fetch_standings."""
    known, used, out = league_teams(conn, league), set(), []
    for r in swehockey.standings(swehockey.get(f"/ScheduleAndResults/Standings/{series}")):
        tid = match_team(r["team"], {k: v for k, v in known.items() if k not in used}) or f"swe:{r['team']}"
        used.add(tid)
        out.append(r | {"teamId": tid, "logo": None})
    return out


def mmss_to_seconds(v: str | None) -> int | None:
    """'18:58' -> 1138 (ice time per game and minutes played are both shown this way)."""
    return int(v.split(":")[0]) * 60 + int(v.split(":")[1]) if v and ":" in v else None


def fetch_summary(league: str, kind: str, ssgt: str, state: str) -> list[dict]:
    """One season's rows from a summary table behind the stats pages: 'players_summary' or 'goalkeepers_summary'.
    Seasons before the stats exist return an empty list; a server error raises requests.HTTPError."""
    r = requests.get(f"{api(league)}/stats-info/{kind}", timeout=60, headers=HEADERS,
                     params={"ssgtUuid": ssgt, "moduleType": kind.split("_", 1)[1], "count": 5000, "provider": LEAGUES[league]["provider"], "state": state})
    r.raise_for_status()
    data = r.json()
    return data[0]["stats"] if data else []


def _team(x: dict) -> str:
    return (x["info"].get("team") or {}).get("code") or x["info"].get("teamCode") or "?"


def save_players(conn, league: str, season: str, ssgt: str, state: str, stage: str) -> int:
    """Replace one season's skater stats of one stage ('regular' or 'playoffs') with what the API has now."""
    stats = fetch_summary(league, "players_summary", ssgt, state)
    # SDHL's feed reports zero hits and zero blocked shots for every player (checked 2024-2026) and has no time on ice,
    # so those are stored as NULL rather than as misleading zeros.
    with conn.transaction():
        conn.execute("DELETE FROM player_stat WHERE league = %s AND season = %s AND stage = %s", (league, season, stage))
        for x in stats:
            i = x["info"]
            conn.execute(
                """INSERT INTO player_stat (league, season, stage, player_uuid, player_name, team_code, gp, tp, g, a, pim, gwg, ppg, sog, hits, bks, plus, minus, plus_minus, toi_seconds)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (league, season, stage, i.get("uuid"), i["fullName"].strip(), _team(x),
                 x["GP"], x["TP"], x["G"], x["A"], x["PIM"], x["GWG"], x["PPG"], x["SOG"],
                 x["Hits"] if league == "shl" else None, x["BkS"] if league == "shl" else None,
                 x["Plus"], x["Minus"], x["PlusMinus"], mmss_to_seconds(x.get("TOI_GP"))),
            )
    return len(stats)


def save_goalies(conn, league: str, season: str, ssgt: str, state: str, stage: str) -> int:
    """Replace one season's goalie stats of one stage with what the API has now. valid_ranking is shl.se's ValidRanking flag;
    SDHL has none (and no minutes), so its rows are ranked later from Swehockey's minutes (fill_from_swehockey)."""
    stats = fetch_summary(league, "goalkeepers_summary", ssgt, state)
    with conn.transaction():
        conn.execute("DELETE FROM goalie_stat WHERE league = %s AND season = %s AND stage = %s", (league, season, stage))
        for x in stats:
            i = x["info"]
            conn.execute(
                """INSERT INTO goalie_stat (league, season, stage, player_uuid, player_name, team_code, gp, gpi, svs, ga, w, t, l, so, mip_seconds, valid_ranking)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (league, season, stage, i.get("uuid"), i["fullName"].strip(), _team(x),
                 x["GP"], x["GPI"], x["SVS"], x["GA"], x["W"], x["T"], x["L"], x["SO"], mmss_to_seconds(x["MIP"]), bool(x.get("ValidRanking"))),
            )
    return len(stats)


def fill_from_swehockey(conn, league: str, season: str, stage: str, series: int | None, codes: dict[str, str]) -> None:
    """Fill one season and stage from Swehockey's 'Players By Team' page where the league site left it empty: skaters or goalies
    it has no rows for, and goalie minutes it lacks (all of SDHL), which also set valid_ranking by Swehockey's 40% rule.
    The page is fetched only while something is missing. `codes` maps Swehockey team names to site team codes, across seasons."""
    if not series:
        return
    q = lambda sql: conn.execute(sql, (league, season, stage)).fetchone()["n"]
    n_sk = q("SELECT count(*) AS n FROM player_stat WHERE league = %s AND season = %s AND stage = %s")
    n_gk = q("SELECT count(*) AS n FROM goalie_stat WHERE league = %s AND season = %s AND stage = %s")
    n_mip = q("SELECT count(mip_seconds) AS n FROM goalie_stat WHERE league = %s AND season = %s AND stage = %s")
    if n_sk and n_gk and n_mip:
        return
    try:
        skaters, goalies = swehockey.players_by_team(swehockey.get(f"/Teams/Info/PlayersByTeam/{series}"))
    except requests.RequestException as e:
        print(league, season, stage, "Swehockey skipped:", repr(e), flush=True)
        return
    site = conn.execute("SELECT player_name, team_code FROM player_stat WHERE league = %s AND season = %s AND stage = %s"
                        " UNION ALL SELECT player_name, team_code FROM goalie_stat WHERE league = %s AND season = %s AND stage = %s",
                        (league, season, stage) * 2).fetchall()
    codes |= swehockey.learn_codes(skaters + goalies, site)
    code = lambda team: codes.get(team, team)  # ponytail: a club no site row ever matched keeps Swehockey's full name as its code
    ranked = swehockey.ranked(goalies)
    for g in goalies:
        g["ranked"] = (g["team"], g["name"]) in ranked
    with conn.transaction():
        if not n_sk:
            for x in skaters:
                conn.execute("""INSERT INTO player_stat (league, season, stage, player_name, team_code, gp, tp, g, a, pim, gwg, ppg, sog, plus, minus, plus_minus)
                                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                             (league, season, stage, x["name"], code(x["team"]), x["gp"], x["tp"], x["g"], x["a"], x["pim"], x["gwg"], x["ppg"],
                              x["sog"], x["plus"], x["minus"], x["plus_minus"]))
        if not n_gk:
            for x in goalies:
                conn.execute("""INSERT INTO goalie_stat (league, season, stage, player_name, team_code, gp, gpi, svs, ga, w, l, so, mip_seconds, valid_ranking)
                                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                             (league, season, stage, x["name"], code(x["team"]), x["gp"], x["gpi"], x["svs"], x["ga"], x["w"], x["l"], x["so"], x["mip"], x["ranked"]))
        elif not n_mip:
            rows = conn.execute("SELECT id, player_name, team_code, gpi FROM goalie_stat WHERE league = %s AND season = %s AND stage = %s",
                                (league, season, stage)).fetchall()
            for rid, (mip, valid) in swehockey.match_goalies(rows, goalies, code).items():
                conn.execute("UPDATE goalie_stat SET mip_seconds = %s, valid_ranking = %s WHERE id = %s", (mip, valid, rid))
    print(league, season, stage, "Swehockey:", len(skaters) if not n_sk else 0, "skaters,", len(goalies), "goalies", flush=True)


def fetch_games(league: str, ssgt: str) -> list[dict]:
    """Played games of one season and game type from the site's games module, shaped for counts.final_winner."""
    r = requests.get(f"{api(league)}/stats-info/games_games", timeout=60, headers=HEADERS,
                     params={"ssgtUuid": ssgt, "moduleType": "games", "count": 5000, "provider": LEAGUES[league]["provider"], "state": "closed"})
    r.raise_for_status()
    data = r.json()
    return [{"date": g["startDateTime"], "home": g["homeTeamName"], "away": g["awayTeamName"], "hg": g["homeTeamResult"], "ag": g["awayTeamResult"]}
            for g in (data[0]["games"].values() if data else []) if g.get("played")]


def update_champions(conn) -> None:
    """Set each finished season's SM champion: the winner of the final, from the site's playoff games (SHL), else from
    Swehockey's playoff page (SDHL, which has no games module, and SHL seasons whose games shl.se lists without names). The name is matched to a club in that season's table."""
    for s in conn.execute("""SELECT league, name, playoff_ssgt, swe_playoff FROM season WHERE champion_id IS NULL
                             AND COALESCE(playoff_state, state) = 'closed' AND (playoff_ssgt IS NOT NULL OR swe_playoff IS NOT NULL)
                             ORDER BY league, name""").fetchall():
        if (s["league"], s["name"]) in NO_CHAMPION:
            continue
        teams = league_teams(conn, s["league"], s["name"])
        sources = []  # the site's playoff games first, Swehockey's final as the fallback (shl.se omits names in 2013/14, uses codes in 2017-2022)
        if LEAGUES[s["league"]]["games"] and s["playoff_ssgt"]:
            sources.append(lambda: final_winner(fetch_games(s["league"], s["playoff_ssgt"])))
        if s["swe_playoff"]:
            sources.append(lambda: swehockey.final(swehockey.get(f"/ScheduleAndResults/Overview/{s['swe_playoff']}")))
        tid = None
        for source in sources:
            try:
                final = source()
            except requests.RequestException as e:
                print(s["league"], s["name"], "champion source skipped:", repr(e), flush=True)
                continue
            tid = final and match_team(final[0], teams)
            if tid:
                break
        if not tid:
            print(s["league"], s["name"], "champion not found", flush=True)
            continue
        conn.execute("UPDATE season SET champion_id = %s, champion_name = %s WHERE league = %s AND name = %s",
                     (tid, teams[tid], s["league"], s["name"]))
        print(s["league"], s["name"], "champion", teams[tid], flush=True)


def refresh_summaries(conn) -> None:
    """Fetch skater and goalie stats (regular season and playoffs) for seasons that have none, and re-fetch the seasons in
    progress. Closed seasons are final. Then fill what the site lacks from Swehockey. A season the API cannot serve (SDHL 2014/15
    returns HTTP 500) is logged and skipped, not allowed to stop the others. Newest seasons first, so Swehockey team names
    learned there also name the clubs of older seasons."""
    codes: dict[str, dict] = {league: {} for league in LEAGUES}
    for s in conn.execute("SELECT * FROM season ORDER BY league, name DESC").fetchall():
        for stage, ssgt, state, series in (("regular", s["ssgt"], s["state"], s["swe_regular"]),
                                           ("playoffs", s["playoff_ssgt"], s["playoff_state"] or s["state"], s["swe_playoff"])):
            for table, save in (("player_stat", save_players), ("goalie_stat", save_goalies)):
                have = conn.execute(f"SELECT 1 FROM {table} WHERE league = %s AND season = %s AND stage = %s LIMIT 1",
                                    (s["league"], s["name"], stage)).fetchone()
                if not ssgt or (have and state == "closed"):
                    continue
                try:
                    print(s["league"], s["name"], stage, table, save(conn, s["league"], s["name"], ssgt, state, stage), "rows", flush=True)
                except requests.RequestException as e:
                    print(s["league"], s["name"], stage, table, "unavailable on the league site, trying Swehockey:", e.response.status_code if e.response is not None else e, flush=True)
                time.sleep(0.5)
            fill_from_swehockey(conn, s["league"], s["name"], stage, series, codes[s["league"]])


def sync(conn) -> None:
    for league in LEAGUES:
        discover_seasons(conn, league)
        discover_swehockey(conn, league)
    for s in conn.execute("SELECT league, name, ssgt, state, swe_regular FROM season ORDER BY league, name DESC").fetchall():
        have = conn.execute("SELECT 1 FROM standing WHERE league = %s AND season = %s LIMIT 1", (s["league"], s["name"])).fetchone()
        if have and s["state"] == "closed":
            continue
        try:
            rows = fetch_standings(s["league"], s["ssgt"]) if s["ssgt"] else []
            if not rows and s["swe_regular"] and s["state"] == "closed":  # the site has no table (SDHL 2011/12-2015/16)
                rows = swehockey_standings(conn, s["league"], s["name"], s["swe_regular"])
        except requests.RequestException as e:
            print(s["league"], s["name"], "standings skipped:", repr(e), flush=True)
            continue
        save_standings(conn, s["league"], s["name"], rows)
        print(s["league"], s["name"], len(rows), "teams", flush=True)
        time.sleep(0.5)  # be polite
    fetch_logos(conn)
    refresh_summaries(conn)
    update_champions(conn)


def daily(conn) -> None:
    """Once a day, per league: pick up new seasons, refresh the season in progress (standings and player stats), new logos."""
    for league in LEAGUES:
        discover_seasons(conn, league)
        discover_swehockey(conn, league)
        refresh_active(conn, league)
    fetch_logos(conn)
    refresh_summaries(conn)
    update_champions(conn)


def main() -> None:
    conn = db.connect()
    db.init(conn)
    while True:  # one failed run must not stop the container: log it and try again later
        try:
            sync(conn)  # initial import: every season not yet stored
            break
        except Exception as e:
            print("initial import failed, retrying in 10 minutes:", repr(e), flush=True)
            time.sleep(600)
    while True:
        time.sleep(24 * 3600)
        try:
            daily(conn)
            print("daily refresh done", flush=True)
        except Exception as e:
            print("daily refresh failed:", repr(e), flush=True)


if __name__ == "__main__":
    main()
