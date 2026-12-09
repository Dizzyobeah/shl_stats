import base64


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


def team_assets(conn) -> dict[str, dict]:
    """{teamId: {'colour', 'logo'}} with the logo as a data URI (None if missing); shared by all pages."""
    return {
        r["team_id"]: {"colour": r["colour"], "logo": f"data:{r['logo_mime']};base64,{base64.b64encode(r['logo']).decode()}" if r["logo"] else None}
        for r in conn.execute("SELECT team_id, colour, logo, logo_mime FROM team")
    }


def careers(rows: list[dict]) -> list[dict]:
    """Career totals per player over all seasons, best total points (TP) first, each with a 1-based 'rank'.
    Old seasons carry no player id, so a no-id row joins the one player with that exact name and an id;
    if several share the name (or none has an id) the name itself is the key."""
    ids: dict[str, set] = {}
    for r in rows:
        if r["player_uuid"]:
            ids.setdefault(r["player_name"], set()).add(r["player_uuid"])
    out: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: r["season"]):
        u = r["player_uuid"] or (next(iter(ids[r["player_name"]])) if len(ids.get(r["player_name"], ())) == 1 else None)
        p = out.setdefault(u or "name:" + r["player_name"], {"name": r["player_name"], "teams": [], "toi_gp": 0, "toi_s": 0, **{k: 0 for k in STAT_KEYS}})
        for k in STAT_KEYS:
            p[k] += r[k] or 0
        if r["team_code"] not in p["teams"]:
            p["teams"].append(r["team_code"])
        if r["toi_seconds"] is not None and r["gp"]:  # ice time is averaged per game, so weight by games played
            p["toi_s"] += r["toi_seconds"] * r["gp"]
            p["toi_gp"] += r["gp"]
    ranked = sorted(out.values(), key=lambda p: (-p["tp"], -p["g"], p["gp"]))
    for i, p in enumerate(ranked, 1):
        p["rank"] = i
        p["toi"] = round(p["toi_s"] / p["toi_gp"]) if p["toi_gp"] else None
        p["tppg"] = p["tp"] / p["gp"] if p["gp"] else 0.0
    return ranked


STAT_KEYS = ("gp", "tp", "g", "a", "pim", "gwg", "ppg", "sog", "hits", "bks", "plus", "minus", "plus_minus")
