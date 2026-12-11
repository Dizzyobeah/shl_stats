import base64
import re


def load_seasons(rows: list[dict]) -> dict[str, dict[str, str]]:
    """{'1975/1976': {teamId: name}} from db.season_rows. Keyed on teamId: stable across renames, unlike the
    display name (and 'Örebro' is two different clubs)."""
    out: dict[str, dict[str, str]] = {}
    for r in rows:
        out.setdefault(r["season"], {})[r["team_id"]] = r["team_name"].strip()
    return out


def race(seasons: dict[str, dict[str, str]]) -> dict:
    """{'seasons': [...], 'teams': {teamId: {'name', 'counts': [cumulative seasons after each season]}}}.
    A team keeps its total through relegation; the latest name wins."""
    labels = list(seasons)
    teams: dict[str, dict] = {}
    total: dict[str, int] = {}
    for s in labels:
        for t, n in seasons[s].items():
            total[t] = total.get(t, 0) + 1
            teams.setdefault(t, {"name": n, "counts": []})["name"] = n
        for t, v in teams.items():
            v["counts"].append(total.get(t, 0))
    for v in teams.values():  # teams that appear later: pad the front with zeros
        v["counts"] = [0] * (len(labels) - len(v["counts"])) + v["counts"]
    return {"seasons": labels, "teams": teams}


def titles(rows: list[dict]) -> dict[str, dict]:
    """{teamId: {'name', 'titles', 'seasons': [...]}} for the team ranked 1 when a season ended.
    Seasons still in progress (state 'active') have no champion yet and are skipped."""
    out: dict[str, dict] = {}
    for r in rows:
        if r["rank"] == 1 and r["state"] != "active":
            t = out.setdefault(r["team_id"], {"name": "", "seasons": []})
            t["name"] = r["team_name"].strip()
            t["seasons"].append(r["season"])
    for t in out.values():
        t["titles"] = len(t["seasons"])
    return out


def _series(games: list[dict]) -> tuple[str, str] | None:
    """(winner, loser) of one series: most wins, then goal difference; None when level."""
    wins: dict[str, int] = {}
    diff: dict[str, int] = {}
    for g in games:
        for t, d in ((g["home"], g["hg"] - g["ag"]), (g["away"], g["ag"] - g["hg"])):
            diff[t] = diff.get(t, 0) + d
            wins[t] = wins.get(t, 0) + (d > 0)
    a, b = sorted(wins, key=lambda t: (wins[t], diff[t]), reverse=True)
    return None if (wins[a], diff[a]) == (wins[b], diff[b]) else (a, b)


def final_winner(games: list[dict]) -> tuple[str, str] | None:
    """(winner, loser) of a playoff's final: the last series between two teams that had not lost an earlier series, so a
    bronze match played after the final (SHL 1975/76) is not taken for it. Works for shl.se's game list and Swehockey's
    (keys date, home, away, hg, ag). None without games or when the final is level."""
    series: dict[frozenset, list] = {}
    for g in games:
        if g["home"] and g["away"] and g["home"] != g["away"]:  # shl.se lists some seasons' games without names
            series.setdefault(frozenset((g["home"], g["away"])), []).append(g)
    lost: set[str] = set()
    final = None
    for pair, gs in sorted(series.items(), key=lambda kv: max(g["date"] for g in kv[1])):
        result = _series(gs)
        if not pair & lost:
            final = result
        if result:
            lost.add(result[1])
    return final


def _norm(name: str) -> str:
    return re.sub(r"[\s.\-]", "", name.casefold())


def match_team(name: str, candidates: dict[str, str]) -> str | None:
    """The key of the candidate {key: name} that a name from another source refers to: the candidate's name (or its part
    before '/') must be contained in it, ignoring case and spaces; the longest match wins. 'Linköpings HC' -> 'Linköping',
    'Luleå HF' -> 'Luleå/MSSK', 'HV 71' -> 'HV71', 'Skellefteå AIK' -> 'Skellefteå' rather than 'AIK'."""
    n, best, length = _norm(name), None, 0
    for key, cand in candidates.items():
        for part in {_norm(cand), _norm(cand.split("/")[0])}:
            if part and part in n and len(part) > length:
                best, length = key, len(part)
    return best


def team_assets(conn) -> dict[str, dict]:
    """{teamId: {'colour', 'logo'}} with the logo as a data URI (None if missing); shared by all pages."""
    return {
        r["team_id"]: {"colour": r["colour"], "logo": f"data:{r['logo_mime']};base64,{base64.b64encode(r['logo']).decode()}" if r["logo"] else None}
        for r in conn.execute("SELECT team_id, colour, logo, logo_mime FROM team")
    }


def _player_key(rows: list[dict]):
    """Old seasons carry no player id, so a no-id row joins the one player with that exact name and an id;
    if several share the name (or none has an id) the name itself is the key."""
    ids: dict[str, set] = {}
    for r in rows:
        if r["player_uuid"]:
            ids.setdefault(r["player_name"], set()).add(r["player_uuid"])

    def key(r: dict) -> str:
        if r["player_uuid"]:
            return r["player_uuid"]
        u = ids.get(r["player_name"], set())
        return next(iter(u)) if len(u) == 1 else "name:" + r["player_name"]
    return key


def _aggregate(rows: list[dict], keys: tuple[str, ...]) -> dict[str, dict]:
    """Career sums per player over all seasons, plus the teams in order of appearance."""
    key = _player_key(rows)
    out: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: r["season"]):
        p = out.setdefault(key(r), {"name": r["player_name"], "teams": [], **{k: None for k in keys}})
        for k in keys:  # None stays None when no season recorded the stat (SDHL has no hits or blocked shots)
            if r[k] is not None:
                p[k] = (p[k] or 0) + r[k]
        if r["team_code"] not in p["teams"]:
            p["teams"].append(r["team_code"])
    return out


def careers(rows: list[dict]) -> list[dict]:
    """Skater career totals, best total points (TP) first, each with a 1-based 'rank'.
    Ice time is averaged per game, so each season's TOI is weighted by games played."""
    key = _player_key(rows)
    out = _aggregate(rows, STAT_KEYS)
    toi: dict[str, list] = {}
    for r in rows:
        if r["toi_seconds"] is not None and r["gp"]:
            t = toi.setdefault(key(r), [0, 0])
            t[0] += r["toi_seconds"] * r["gp"]
            t[1] += r["gp"]
    ranked = sorted(out.values(), key=lambda p: (-p["tp"], -p["g"], p["gp"]))
    for i, p in enumerate(ranked, 1):
        p["rank"] = i
    for k, p in out.items():
        t = toi.get(k)
        p["toi"] = round(t[0] / t[1]) if t else None
        p["tppg"] = p["tp"] / p["gp"] if p["gp"] else 0.0
    return ranked


def goalie_careers(rows: list[dict]) -> list[dict]:
    """Goalie career totals. Goalies with enough ice time to be ranked in at least one season (shl.se's
    ValidRanking flag) come first, by SVS% (the order shl.se uses), each with a 1-based 'rank'. The rest follow
    unranked (rank None). SVS% = saves / shots against; GAA = goals against per 60 minutes."""
    key = _player_key(rows)
    qualified = {key(r) for r in rows if r["valid_ranking"]}
    out = _aggregate(rows, GOALIE_KEYS)
    for k, p in out.items():
        svs, ga = p["svs"] or 0, p["ga"] or 0  # SDHL zero-game goalies have NULL counts
        shots = svs + ga
        p["svs_pct"] = 100 * svs / shots if shots else None
        p["gaa"] = 3600 * p["ga"] / p["mip_seconds"] if p["mip_seconds"] else None
        p["qualified"] = k in qualified
    ranked = sorted(out.values(), key=lambda p: (not p["qualified"], -(p["svs_pct"] or 0), -p["gp"]))
    rank = 0
    for p in ranked:
        rank += p["qualified"]
        p["rank"] = rank if p["qualified"] else None
    return ranked


STAT_KEYS = ("gp", "tp", "g", "a", "pim", "gwg", "ppg", "sog", "hits", "bks", "plus", "minus", "plus_minus")
GOALIE_KEYS = ("gp", "gpi", "svs", "ga", "w", "t", "l", "so", "mip_seconds")
