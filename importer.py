"""Importer container: loads every SHL/Elitserien season from shl.se into Postgres (standings, logos, player stats),
then refreshes the season in progress once a day, and picks up newly started seasons.
The web container only reads the database. Run as `python importer.py`."""
import colorsys
import pathlib
import json
import re
import time
from collections import Counter

import requests

import db

API = "https://www.shl.se/api/statistics-v2/league-standings"
HEADERS = {"User-Agent": "hockey-stats/0.1"}


def fetch_standings(ssgt: str) -> list[dict]:
    r = requests.get(API, params={"ssgtUuid": ssgt}, timeout=30, headers=HEADERS)
    r.raise_for_status()
    return [
        {"team": x["info"]["code"].strip(), "teamId": x["info"]["teamId"], "logo": x["info"]["teamInfo"].get("teamMedia"),
         "rank": x["Rank"], "gp": x["GP"], "w": x["W"], "otw": x["OTW"], "l": x["L"], "otl": x["OTL"],
         "gf": x["G"], "ga": x["GA"], "pts": x["Points"]}
        for x in r.json()["leagueStandings"]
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


def save_standings(conn, season: str, rows: list[dict]) -> None:
    with conn.transaction():
        for r in rows:
            conn.execute("INSERT INTO team (team_id, logo_url) VALUES (%s, %s) ON CONFLICT (team_id) DO UPDATE SET logo_url = COALESCE(EXCLUDED.logo_url, team.logo_url)", (r["teamId"], r["logo"]))
            conn.execute(
                """INSERT INTO standing (season, team_id, team_name, rank, gp, w, otw, l, otl, gf, ga, pts)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (season, team_id) DO UPDATE SET team_name=EXCLUDED.team_name, rank=EXCLUDED.rank, gp=EXCLUDED.gp,
                   w=EXCLUDED.w, otw=EXCLUDED.otw, l=EXCLUDED.l, otl=EXCLUDED.otl, gf=EXCLUDED.gf, ga=EXCLUDED.ga, pts=EXCLUDED.pts""",
                (season, r["teamId"], r["team"], r["rank"], r["gp"], r["w"], r["otw"], r["l"], r["otl"], r["gf"], r["ga"], r["pts"]),
            )


def refresh_active(conn) -> str | None:
    """Re-fetch the season in progress. Returns its name, or None if the fetch failed."""
    s = conn.execute("SELECT name, ssgt FROM season WHERE state = 'active'").fetchone()
    try:
        save_standings(conn, s["name"], fetch_standings(s["ssgt"]))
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
    Returns [{'name': '2026/2027', 'ssgt': ..., 'state': 'active'|'closed'}] for SHL regular seasons."""
    script = next(m for m in re.findall(r"<script[^>]*>(.*?)</script>", html, re.S) if "ssgtUuid" in m and "__INITIAL_STATE__" in m)
    m = re.match(r"\s*window\.__INITIAL_STATE__=\(function\(([^)]*)\)\{", script)
    i = script.rfind("}(")
    args = script[i + 2:].rstrip().rstrip(";")[:-2]
    args = re.sub(r'(?<![\w"])(?:void 0|Array\(\d+\))', "null", args)
    env = dict(zip(m.group(1).split(","), json.loads("[" + args + "]")))
    w = r"([\w$]+)"  # minified names can contain $
    rec = re.compile(r"\{state:" + w + r",ssgtUuid:" + w + r",gameType:\{uuid:" + w + r",code:" + w + r",deleted:[\w$]+,name:[\w$]+\},season:\{uuid:" + w
                     + r",code:" + w + r",deleted:[\w$]+,name:" + w + r"\},series:\{uuid:" + w + r",code:" + w)
    out = {}
    for g in rec.findall(script[m.end():i]):
        state, ssgt, _, game, _, _, name, _, series = (env.get(x, x) for x in g)
        if series == "SHL" and game == "regular":
            out[name] = {"name": name, "ssgt": ssgt, "state": state}
    return list(out.values())


def discover_seasons(conn) -> None:
    """Add seasons that appeared on shl.se. A season that was active and is now closed gets its final table
    fetched before it is marked closed. Never raises: on any failure the stored seasons are kept."""
    try:
        active = conn.execute("SELECT ssgt FROM season WHERE state = 'active'").fetchone()
        r = requests.get(PAGE, params={"count": 25, "state": "active", "ssgtUuid": active["ssgt"], "moduleType": "standings", "provider": "statnet"}, timeout=30, headers=HEADERS)
        r.raise_for_status()
        found = parse_seasons(r.text)
        if len(found) < 40:  # the page layout probably changed; don't trust a partial parse
            raise ValueError(f"only {len(found)} seasons parsed")
        known = {x["name"]: x for x in conn.execute("SELECT name, ssgt, state FROM season").fetchall()}
        for f in found:
            k = known.get(f["name"])
            if k is None:
                conn.execute("INSERT INTO season (name, ssgt, state) VALUES (%(name)s, %(ssgt)s, %(state)s)", f)
                print("new season", f["name"], f["state"], flush=True)
            elif k["state"] == "active" and f["state"] == "closed":
                save_standings(conn, f["name"], fetch_standings(f["ssgt"]))  # final table first, then close
                conn.execute("UPDATE season SET state = 'closed' WHERE name = %s", (f["name"],))
                print("closed season", f["name"], flush=True)
    except (requests.RequestException, ValueError, StopIteration, AttributeError, TypeError) as e:
        print("season discovery failed, keeping stored seasons:", repr(e), flush=True)


def mmss_to_seconds(v: str | None) -> int | None:
    """'18:58' -> 1138 (ice time per game and minutes played are both shown this way)."""
    return int(v.split(":")[0]) * 60 + int(v.split(":")[1]) if v and ":" in v else None


def fetch_summary(kind: str, ssgt: str) -> list[dict]:
    """One season's rows from the summary tables behind shl.se's statistics pages: kind is 'players_summary' or 'goalkeepers_summary'."""
    r = requests.get(f"{API.rsplit('/', 1)[0]}/stats-info/{kind}", timeout=60, headers=HEADERS,
                     params={"ssgtUuid": ssgt, "moduleType": "summary", "count": 5000, "provider": "statnet", "state": "closed"})
    r.raise_for_status()
    data = r.json()
    return data[0]["stats"] if data else []  # seasons before the stats exist return an empty list


def _team(x: dict) -> str:
    return (x["info"].get("team") or {}).get("code") or x["info"].get("teamCode") or "?"


def save_players(conn, season: str, ssgt: str) -> int:
    """Replace one season's skater stats with what the API has now."""
    stats = fetch_summary("players_summary", ssgt)
    with conn.transaction():
        conn.execute("DELETE FROM player_stat WHERE season = %s", (season,))
        for x in stats:
            i = x["info"]
            conn.execute(
                """INSERT INTO player_stat (season, player_uuid, player_name, team_code, gp, tp, g, a, pim, gwg, ppg, sog, hits, bks, plus, minus, plus_minus, toi_seconds)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (season, i.get("uuid"), i["fullName"].strip(), _team(x),
                 x["GP"], x["TP"], x["G"], x["A"], x["PIM"], x["GWG"], x["PPG"], x["SOG"], x["Hits"], x["BkS"], x["Plus"], x["Minus"], x["PlusMinus"],
                 mmss_to_seconds(x["TOI_GP"])),
            )
    return len(stats)


def save_goalies(conn, season: str, ssgt: str) -> int:
    """Replace one season's goalie stats with what the API has now."""
    stats = fetch_summary("goalkeepers_summary", ssgt)
    with conn.transaction():
        conn.execute("DELETE FROM goalie_stat WHERE season = %s", (season,))
        for x in stats:
            i = x["info"]
            conn.execute(
                """INSERT INTO goalie_stat (season, player_uuid, player_name, team_code, gp, gpi, svs, ga, w, t, l, so, mip_seconds, valid_ranking)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (season, i.get("uuid"), i["fullName"].strip(), _team(x),
                 x["GP"], x["GPI"], x["SVS"], x["GA"], x["W"], x["T"], x["L"], x["SO"], mmss_to_seconds(x["MIP"]), bool(x.get("ValidRanking"))),
            )
    return len(stats)


def refresh_summaries(conn) -> None:
    """Fetch skater and goalie stats for seasons that have none, and re-fetch the active season. Closed seasons are final."""
    for s in conn.execute("SELECT name, ssgt, state FROM season ORDER BY name").fetchall():
        for table, save in (("player_stat", save_players), ("goalie_stat", save_goalies)):
            have = conn.execute(f"SELECT 1 FROM {table} WHERE season = %s LIMIT 1", (s["name"],)).fetchone()
            if have and s["state"] == "closed":
                continue
            print(s["name"], table, save(conn, s["name"], s["ssgt"]), "rows", flush=True)
            time.sleep(0.5)


def sync(conn) -> None:
    discover_seasons(conn)
    for s in conn.execute("SELECT name, ssgt, state FROM season ORDER BY name").fetchall():
        have = conn.execute("SELECT 1 FROM standing WHERE season = %s LIMIT 1", (s["name"],)).fetchone()
        if have and s["state"] == "closed":
            continue
        rows = fetch_standings(s["ssgt"])
        save_standings(conn, s["name"], rows)
        print(s["name"], len(rows), "teams", flush=True)
        time.sleep(0.5)  # be polite
    fetch_logos(conn)
    refresh_summaries(conn)


def daily(conn) -> None:
    """Once a day: pick up new seasons, refresh the season in progress (standings and player stats), new logos."""
    discover_seasons(conn)
    refresh_active(conn)
    fetch_logos(conn)
    refresh_summaries(conn)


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
