#!/usr/bin/env python3
"""Query the shl.se statistics API (the tables behind shl.se/game-stats/*) without hand-building URLs.

Examples:
  shl_query.py players_summary --season 2025/2026 --limit 10
  shl_query.py players_summary --all-time --limit 10
  shl_query.py goalkeepers_summary --season 2024/2025 --team FBK
  shl_query.py players_summary --season 2025/2026 --position D --sort G:desc --limit 5
  shl_query.py games_games --season 2025/2026 --team BIF --outcome w
  shl_query.py standings_standings --season 2025/2026 --last 5
  shl_query.py --list-seasons            # season names, game types and ssgt ids
  shl_query.py --list-teams 2025/2026    # team codes and uuids that season

Standard library only. Any filter not covered by a flag can be passed with --param key=value.
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request

BASE = "https://www.shl.se/api/statistics-v2"
HEADERS = {"User-Agent": "shl-stats-skill/0.1"}


def get(path: str, **params):
    url = f"{BASE}/{path}?{urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=90) as r:
        return json.load(r)


def layout() -> list[dict]:
    """Every season x series x game type with its ssgt id and the teams that played (statnet provider)."""
    data = get("layout-info", statisticsType="players", currentLocale="en")
    return next(x for x in data if x["provider"] == "statnet")["originalSeasonSeriesGameTypeTeams"]


def find_ssgt(season: str, game_type: str) -> dict:
    """Accepts '2025/2026', '2025/26' or '2025'."""
    start = season.split("/")[0]
    for e in layout():
        if e["series"]["code"] == "SHL" and e["gameType"]["code"] == game_type and e["season"]["name"].split("/")[0] == start:
            return e
    sys.exit(f"No SHL {game_type} season matching {season!r}. Use --list-seasons.")


def team_uuid(entry: dict, code: str) -> str:
    for t in entry["teams"]:
        if code.upper() in (t["name"]["code"].upper(), t["uuid"].upper()):
            return t["uuid"]
    sys.exit(f"Team {code!r} not in {entry['season']['name']}. Use --list-teams {entry['season']['name']}.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("module", nargs="?", help="resource_module, e.g. players_summary, goalkeepers_summary, teams_result, games_games, standings_standings")
    ap.add_argument("--season", help="e.g. 2025/2026 (default: the active season)")
    ap.add_argument("--game-type", default="regular", help="regular | playoff | qualdown | playin")
    ap.add_argument("--all-time", action="store_true", help="ssgtUuid=All: all-time aggregate (server caps it at 500 rows)")
    ap.add_argument("--team", help="team code (FBK) or uuid")
    ap.add_argument("--vs-team", help="opponent team code or uuid")
    ap.add_argument("--location", choices=["all", "home", "away"])
    ap.add_argument("--outcome", choices=["all", "w", "l", "t"])
    ap.add_argument("--position", choices=["F", "D", "GK"], help="players only")
    ap.add_argument("--age-group", choices=["Junior", "Rookie"], help="sent as status=")
    ap.add_argument("--decided-in", choices=["reg", "ot", "ps"], help="games only")
    ap.add_argument("--last", type=int, help="only the last N games (lastX)")
    ap.add_argument("--sort", help="column[:desc|:asc], e.g. TP:desc")
    ap.add_argument("--count", type=int, default=5000)
    ap.add_argument("--limit", type=int, help="print only the first N rows")
    ap.add_argument("--param", action="append", default=[], metavar="KEY=VALUE", help="any other query parameter")
    ap.add_argument("--json", action="store_true", help="print raw rows as JSON instead of a table")
    ap.add_argument("--list-seasons", action="store_true")
    ap.add_argument("--list-teams", metavar="SEASON")
    a = ap.parse_args()

    if a.list_seasons:
        for e in sorted(layout(), key=lambda e: (e["season"]["name"], e["gameType"]["code"])):
            if e["series"]["code"] == "SHL":
                print(f"{e['season']['name']}  {e['gameType']['code']:9} {e['state']:7} {e['ssgtUuid']}")
        return
    if a.list_teams:
        for t in find_ssgt(a.list_teams, "regular")["teams"]:
            print(f"{t['name']['code']:6} {t['uuid']}  {t['name']['medium']}")
        return
    if not a.module or "_" not in a.module:
        sys.exit("module is required, like players_summary (see --help)")

    entry = None
    if a.all_time:
        ssgt, state = "All", "closed"
    else:
        entry = (find_ssgt(a.season, a.game_type) if a.season
                 else next(e for e in layout() if e["state"] == "active" and e["series"]["code"] == "SHL" and e["gameType"]["code"] == a.game_type))
        ssgt, state = entry["ssgtUuid"], entry["state"]

    params = {"ssgtUuid": ssgt, "moduleType": a.module.split("_", 1)[1], "provider": "statnet", "state": state, "count": a.count,
              "location": a.location, "outcome": a.outcome, "positionUuid": a.position, "status": a.age_group,
              "decidedIn": a.decided_in, "lastX": a.last}
    if a.team or a.vs_team:
        if entry is None:
            sys.exit("--team/--vs-team need a season (not --all-time): team ids differ per season")
        params["teamUuid"] = team_uuid(entry, a.team) if a.team else None
        params["vsTeamUuid"] = team_uuid(entry, a.vs_team) if a.vs_team else None
    if a.sort:
        key, _, order = a.sort.partition(":")
        params["sortKey"], params["invert"] = key, str(order.lower() != "asc").lower()
    params |= dict(p.split("=", 1) for p in a.param)

    data = get(f"stats-info/{a.module}", **params)
    if not data or not data[0].get("stats"):
        sys.exit("No rows (an empty list means no data for these filters, e.g. goalie stats before 2006/07).")
    table = data[0]
    cols = [c["name"] for c in table["dataColumns"]]
    rows = []
    for s in table["stats"]:
        row = dict(s)
        info = row.pop("info", None) or {}
        if "Player" in cols:  # the Player/Team columns are placeholders (0); the real values are in info
            row["Player"] = info.get("fullName")
        if "Team" in cols and isinstance(row.get("Team"), int):
            row["Team"] = (info.get("team") or {}).get("code") or info.get("teamCode")
        rows.append(row)
    rows = rows[: a.limit] if a.limit else rows
    if a.json:
        json.dump(rows, sys.stdout, ensure_ascii=False, indent=1)
        return
    print("\t".join(cols))
    for r in rows:
        print("\t".join(json.dumps(r.get(c), ensure_ascii=False) if isinstance(r.get(c), (dict, list)) else str(r.get(c, "")) for c in cols))
    print(f"# {len(rows)} of {table.get('totalCount', len(table['stats']))} rows", file=sys.stderr)


if __name__ == "__main__":
    main()
