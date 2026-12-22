"""The read-only JSON API the Next.js frontend (web/) calls from its server: one endpoint per page, each a thin layer over db.Store
(every SQL statement) and the pure logic in counts.py and views.py. Only the frontend's server reaches it (compose network); nothing writes.
Run: uvicorn api:app --port 8000 (DATABASE_URL as for the importer)."""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Response
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

import db
from counts import GoalieBook, Honours, Race, SearchIndex, SkaterBook, Title
from counts import TeamMatcher
from models import SWE_LEAGUES, Fixture, Goalie, Skater, local_now, sm_league
from views import (LEAGUE_LABELS, NAMES, RACE_TITLE, STAGE, STAGE_LABELS, STANDINGS_SOURCE, TITLE_CAPTION, cup_sections, LeaderSpec, PlayerView, SeasonView, SeriesTree, TeamGames,
                   TeamView, league_stages, table, title_rows, todays_games)

POOL: ConnectionPool | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global POOL
    POOL = ConnectionPool(os.environ["DATABASE_URL"], kwargs={"row_factory": dict_row, "autocommit": True}, min_size=1, max_size=10)
    yield
    POOL.close()


app = FastAPI(title="Hockey stats API", lifespan=lifespan)


def store():
    """One pooled connection per request (replaced by a fake in the tests)."""
    with POOL.connection() as conn:
        yield db.Store(conn)


def known(league: str) -> str:
    if league not in LEAGUE_LABELS:
        raise HTTPException(404, "No such league")
    return league


def missing(what: str):
    raise HTTPException(404, what)


_SEARCH: dict = {}
SEARCH_TTL = 3600  # the importer refreshes daily, so an hour-old index is current enough


def reset_cache() -> None:
    _SEARCH.clear()


def search_index(s: db.Store) -> SearchIndex:
    built, index = _SEARCH.get("index", (0.0, None))
    if index is None or time.monotonic() - built > SEARCH_TTL:
        index = SearchIndex(s.search_players(), s.search_teams(), s.search_seasons(), LEAGUE_LABELS)
        _SEARCH["index"] = (time.monotonic(), index)
    return index


@app.get("/health")
def health() -> dict:
    return {"ok": True}


def title_kinds(league: str) -> list[str]:
    return ["winners"] if league in SWE_LEAGUES else ["champions", "winners"]  # only the SM leagues have an SM final


def menu() -> dict:
    """The menus: every league with its label, its stages, its title kinds and whether it has a series menu. Static (no database), so the
    frontend keeps a copy (web/src/generated/menu.json, `python api.py menu`) and its menus are prerendered."""
    return {"leagues": [{"key": k, "label": label, "series_menu": k in SWE_LEAGUES and SWE_LEAGUES[k].series_menu, "parent": SWE_LEAGUES[k].parent if k in SWE_LEAGUES else None, "titles": title_kinds(k),
                         "stages": [{"key": st, "label": STAGE_LABELS[st]} for st in league_stages(k)]} for k, label in LEAGUE_LABELS.items()]}


@app.get("/meta")
def meta() -> dict:
    return menu()


@app.get("/logo/{team_id:path}")
def logo(team_id: str, s: db.Store = Depends(store)) -> Response:
    found = s.logo(team_id) or missing("No logo")
    return Response(found[0], media_type=found[1], headers={"Cache-Control": "public, max-age=86400"})


@app.get("/search")
def search(q: str = "", s: db.Store = Depends(store)) -> dict:
    hits = search_index(s).find(q) if q.strip() else []
    return {group: [{"label": h.label, "url": h.url} for h in hits if h.kind == kind] for kind, group in
            (("player", "players"), ("team", "teams"), ("season", "seasons"))}


@app.get("/{league}/race")
def race(league: str, s: db.Store = Depends(store)) -> dict:
    league = known(league)
    return {"title": RACE_TITLE[league], "ready": bool(s.ready(league))} | Race.from_rows(s.season_rows(league)).to_dict(s.team_assets())


@app.get("/{league}/standings")
def standings(league: str, s: db.Store = Depends(store)) -> dict:
    """A league's landing page: the standings of its active season (else its newest) and the league page they stand for."""
    league = known(league)
    season = s.active_season(league) or s.newest_season(league)
    rows = s.season_standings(league, season) if season else []
    sections = cup_sections(s.cup_rows(league, season)) + [{"title": t, "table": tab} for t, tab in
                                                          SeasonView(league, season, rows, None, s.team_assets()).group_tables(LEAGUE_LABELS[league])] if rows else []
    return {"ready": bool(s.ready(league)), "season": season if rows else None, "source": STANDINGS_SOURCE[league], "sections": sections}


@app.get("/{league}/today")
def today(league: str, s: db.Store = Depends(store)) -> dict:
    """The banner on the standings page, never empty until the season is over: `kind` is 'today' (today's games, with the live score),
    'upcoming' (none today: the next game day's), 'latest' (none left to schedule but the season still runs, e.g. between playoff rounds:
    the newest played day's games) or 'over' (the playoffs are done: no table, the `winner` instead: the champion or playoff winner (`decided` playoffs), else the table leader (`decided` table)).
    `live`: a game is on, so the page refreshes itself."""
    league = known(league)
    day = local_now().date().isoformat()
    fixtures, winner, decided = s.fixtures_from(league, day), None, "playoffs"
    kind = "today" if fixtures and fixtures[0].played_on == day else "upcoming"
    if not fixtures:
        newest = (s.seasons(league) or [None])[0]
        if newest and (newest["playoff_state"] or newest["state"]) == "closed":
            kind = "over"
            champion = s.season_champion(league, newest["name"])
            table_rows = s.season_standings(league, newest["name"])
            winner = champion[1] if champion else (table_rows[0]["team_name"] if table_rows else None)
            decided = "playoffs" if champion else "table"  # no final found: only the regular season's winner is known
        else:
            kind = "latest"
            fixtures = [Fixture(g.played_on, None, g.home_name or "", g.away_name or "", g.venue, g.home_goals, g.away_goals, "final", g.decided_in, g.home_id, g.away_id)
                        for g in s.latest_games(league) if g.home_goals is not None]
    date = fixtures[0].played_on if fixtures else day
    return {"date": date, "kind": kind, "winner": winner, "decided": decided, "live": any(f.state == "live" for f in fixtures),
            "table": todays_games(league, fixtures, s.team_assets())}


@app.get("/{league}/titles")
def titles(league: str, kind: str | None = None, s: db.Store = Depends(store)) -> dict:
    """SM champions (SHL, SDHL) or regular-season winners (every league; the only kind for the Swehockey-only leagues)."""
    league = known(league)
    kinds = title_kinds(league)
    kind = kind if kind in kinds else kinds[0]
    board = Title.board(s.season_rows(league) if kind == "winners" else s.champion_rows(league))
    return {"ready": bool(s.ready(league)), "kinds": kinds, "kind": kind, "caption": TITLE_CAPTION["winners" if kind == "winners" else league],
            "rows": title_rows(board, s.team_assets())}


@app.get("/{league}/leaders")
def leaders(league: str, kind: str = "players", stage: str = "regular", current: bool = False, s: db.Store = Depends(store)) -> dict:
    """A top list: players (by TP) or goalies (by SVS%), all time or the current season, for one stage; at most 500 rows."""
    league = known(league)
    if kind not in ("players", "goalies") or stage not in league_stages(league):
        missing("No such list")
    spec = LeaderSpec(kind, current)
    season = s.active_season(league) or None if current else None
    rows = (s.player_rows if kind == "players" else s.goalie_rows)(league, season, stage)
    careers = (SkaterBook if kind == "players" else GoalieBook)(rows).careers()[:500]
    return {"ready": bool(s.ready(league)), "title": spec.title(league, stage), "caption": spec.caption(league, stage, season), "season": season,
            "table": spec.table(careers, league, s.photos(league), s.club_ids(league)).json()}


@app.get("/{league}/players/{uuid}")
def player(league: str, uuid: str, s: db.Store = Depends(store)) -> dict:
    league = known(league)
    skaters, goalies = s.season_lines(Skater, league, uuid), s.season_lines(Goalie, league, uuid)
    if not (skaters or goalies):
        missing("No player with that id")
    view = PlayerView(s.player(league, uuid) or None, skaters, goalies)
    view.log_rows = s.game_log_rows(view.log_kind, league, uuid)
    careers = []
    for stage in league_stages(league):
        df = view.career(stage)
        if not df.empty and df["GP"].notna().any():
            careers.append({"stage": stage, "label": f"{STAGE[stage]} career", "table": table(df)})
    return {"name": view.name, "bio": view.bio(), "photo": view.profile.get("photo_url"), "goalie": view.goalie, "careers": careers,
            "seasons": view.seasons_table(league, s.club_ids(league)),
            "log": [{"season": season, "table": table(view.game_log(season))} for season in view.seasons_list()]}


def honours(s: db.Store, league: str, team_id: str, name: str) -> Honours:
    """A club's SM golds and finals, whatever series it plays in now: its SM league's final, found by the club's id there or, from another
    league (HockeyAllsvenskan's 'Södertälje SK' for SHL's 'Södertälje'), by name. Men's and women's leagues never mix (models.sm_league)."""
    sm = sm_league(league)
    if not sm:
        return Honours()
    # ponytail: matched by name, so a club renamed beyond containment ('Linköpings HC' -> 'Linköping' is fine) is missed; add an id map if one shows up
    tid = team_id if sm == league else TeamMatcher(s.league_teams(sm)).match(name)
    return Honours.from_finals(s.final_rows(sm), tid) if tid else Honours()


@app.get("/{league}/teams/{team_id:path}")  # :path, since Swehockey ids can hold a slash
def team(league: str, team_id: str, s: db.Store = Depends(store)) -> dict:
    """A club's page: facts, totals per season, titles and every season's roster (the frontend opens ?season= first)."""
    league = known(league)
    names = s.league_teams(league)
    if team_id not in names:
        missing("No club with that id")
    uuid = s.team_uuid(team_id) or None
    view = TeamView(league, team_id, uuid, s.team_seasons(league, uuid) if uuid else [], s.team_standings(league, team_id),
                    honours(s, league, team_id, names[team_id]), s.rosters(league, uuid) if uuid else {}, club=(s.club_info(league, uuid) or None) if uuid else None)
    return {"name": names[team_id], "titles": view.titles(), "club": view.club(), "stats": table(view.stats_frame()),
            "active_season": s.active_season(league) or None,
            "rosters": [{"season": season} | view.roster(season) for season in view.roster_seasons()]}


@app.get("/{league}/season")
def season(league: str, name: str, s: db.Store = Depends(store)) -> dict:
    """A season's standings and champion; for a Swehockey-only league also its series menu."""
    league = known(league)
    standings = s.season_standings(league, name)
    if not standings:
        missing("No standings for that season")
    view = SeasonView(league, name, standings, s.season_champion(league, name) or None, s.team_assets())
    series = stages = None
    if league in SWE_LEAGUES:
        row = next((r for r in s.seasons(league) if r["name"] == name), None)
        read = {row[col]: label for col, label in (("swe_regular", "regular season"), ("swe_playoff", "playoffs")) if row and row[col]}
        series = SeriesTree(s.swe_series(league, name), read).json() or None
        stages = season_stages(s, league, name)
    return {"name": name, "champion_line": view.champion_line(), "standings": view.standings(), "series": series, "stages": stages}


def season_stages(s: db.Store, league: str, season: str) -> list[dict]:
    """One season's stages together (regular season, playoffs, play-out and the other series read as stages), each with its own top ten
    players and goalies: a stage without stats has no section."""
    out, photos, clubs = [], s.photos(league), s.club_ids(league)
    for stage in league_stages(league):
        skaters, goalies = s.player_rows(league, season, stage), s.goalie_rows(league, season, stage)
        if skaters or goalies:
            top = lambda kind, rows, book: LeaderSpec(kind, False).table(book(rows).careers()[:10], league, photos, clubs).json() if rows else None
            out.append({"stage": stage, "label": STAGE_LABELS[stage], "players": top("players", skaters, SkaterBook), "goalies": top("goalies", goalies, GoalieBook)})
    return out


@app.get("/{league}/series")
def series(league: str, s: db.Store = Depends(store)) -> dict:
    league = known(league)
    if league not in SWE_LEAGUES:
        missing("Only the Swehockey-only leagues have a series menu")
    read = {}
    for r in s.seasons(league):
        read |= {r[col]: label for col, label in (("swe_regular", "regular season"), ("swe_playoff", "playoffs")) if r[col]}
    return {"title": f"{NAMES[league]}: series per season", "tree": SeriesTree(s.swe_series(league), read).json()}


@app.get("/{league}/games")
def games(league: str, season: str | None = None, team: str | None = None, s: db.Store = Depends(store)) -> dict:
    """One team's games of a season; without a choice, the newest season and the first team by name."""
    league = known(league)
    seasons = s.game_seasons(league)
    season = season if season in seasons else (seasons[0] if seasons else None)
    names = s.league_teams(league, season) if season else {}
    teams = sorted(names, key=names.get)
    team = team if team in names else (teams[0] if teams else None)
    rows = TeamGames(s.team_games(league, season, team), team, names).frame() if team else None
    return {"ready": bool(s.ready(league)), "seasons": seasons, "season": season, "teams": [{"id": t, "name": names[t]} for t in teams], "team": team,
            "table": table(rows) if rows is not None else None}


if __name__ == "__main__":
    import json
    import sys
    if sys.argv[1:] == ["menu"]:
        print(json.dumps(menu(), ensure_ascii=False, indent=2))
