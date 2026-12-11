# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Streamlit app over two leagues, SHL/Elitserien (men, 1975/76 → now) and SDHL (women, 2013/14 → now), fed from the shl.se and sdhl.se statistics JSON APIs into PostgreSQL. A sidebar menu picks the league; every page shows the same statistics for it: animated bar-chart race of cumulative seasons per team, league titles, and top players/goalies (all time and current season). Deployed with Dokploy from `docker-compose.yml`.

## Commands

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # dev env (pytest, psycopg, streamlit)
.venv/bin/python -m pytest tests -q                                      # all tests (pure functions, no DB needed)
.venv/bin/python -m pytest tests -q -k test_careers                      # single test

# Local Postgres, then the two processes (they only talk through the database):
docker run -d --name hockey-pg -e POSTGRES_PASSWORD=pw -e POSTGRES_DB=hockey -p 55432:5432 postgres:17-alpine
export DATABASE_URL=postgresql://postgres:pw@localhost:55432/hockey
.venv/bin/python importer.py                                             # first run loads both leagues (several minutes), then refreshes daily
.venv/bin/python pwa/patch_index.py                                        # once per venv: adds the PWA tags to Streamlit's index.html
.venv/bin/streamlit run asgi.py --server.port 8765 --server.headless true

docker build -t hockey-stats .                                           # one image, two roles
```

`importer.py` blocks forever by design; for a one-off load call `importer.sync(conn)` from a script instead. Headless-Chrome/puppeteer checks against the running app must run with the sandbox disabled (see user memory).

## Architecture

**Two containers, one image** (`docker-compose.yml`): `importer` (`python importer.py`) is the only thing that talks to shl.se and writes data; `app` (Streamlit) only reads Postgres. The web side shows a "loading" message (`ui.ready()`) until the importer has stored the first standings. The web service must stay named `app`: the Dokploy domain is attached to that service name.

**Data flow**: `schema.sql` (idempotent, applied by `importer.main` via `db.init`) → `importer.py` → tables `season`, `team` (logo bytea + brand colour), `standing`, `player_stat`, `goalie_stat` → `db.py` row loaders → pure functions in `counts.py` (`race`, `titles`, `careers`, `goalie_careers`, `team_assets`) → pages. No JSON/data files exist or may be baked into the image.

**Leagues**: `season`, `standing`, `player_stat` and `goalie_stat` carry a `league` column (`'shl'` or `'sdhl'`) and are keyed by it, because both leagues use season names like `2025/2026`. `team` is keyed by `team_id` alone (the ids differ between leagues). Every `db.py` loader takes a league. The page menu lives in `app.py` (`st.sidebar.selectbox`, key `league_label`); pages read it through `ui.league()`. The schema upgrade for databases created before the column existed is a guarded `DO` block at the end of the table definitions in `schema.sql`; it keeps all existing rows as `shl`.

**Importer specifics** (`importer.py`):
- `LEAGUES` in `importer.py` holds each league's site, provider and series. SHL's season list is discovered from the standings page's minified `window.__INITIAL_STATE__` IIFE (`parse_seasons`: zip params with args, regex over records; names may contain `$`); SDHL's comes from `layout-info` (`layout_seasons`). The SHL `season` rows are also seeded in `schema.sql`. A season flipping `active`→`closed` gets its final table fetched first, then closed.
- API base `https://www.shl.se/api/statistics-v2` (`provider=statnet`) and `https://www.sdhl.se/api/statistics-v2` (`provider=impleo`; `statnet` returns HTTP 500 on SDHL and vice versa). Both use `league-standings?ssgtUuid=` and `stats-info/players_summary`, `goalkeepers_summary` (`moduleType=summary&count=5000`). SDHL's feed reports zero hits and blocked shots for every player, so those are stored as NULL (not zero), and its summary has no time on ice. `info.teamId` is the stable club id across renames.
- A season the API cannot serve (SDHL 2014/15 returns HTTP 500 for players and goalies) is logged and skipped; it must not stop the other seasons.
- Closed seasons already stored are skipped; only the seasons in progress are re-fetched daily. Logos are downloaded once; brand colour is picked from the SVG (`brand_colour`), hand-fixable with `UPDATE team SET colour=…`.

**Pages**: `app.py` is only the `st.navigation` router. `race_page.py` injects JSON into `race.html` (custom SVG + requestAnimationFrame chart, sized from the iframe/window, rows rescale as teams enter) and shows it with `st.iframe`; `titles_page.py` renders an HTML/CSS bar list in an iframe; both use `ui.fit_iframe()` (CSS overrides for Streamlit's fixed 600px iframe wrapper, phone breakpoint at 640px). The four player/goalie pages are thin wrappers over `leaders.py`.

## PWA

Streamlit has no built-in PWA support (1.68 ships no manifest link or service worker). The app is installable via `asgi.py`: `st.App("app.py", routes=[...])` serves `pwa/manifest.webmanifest`, `sw.js` and the icons at the site root (the worker must live at `/` to control `/`). The manifest `<link>` and worker registration are injected into Streamlit's own `static/index.html` by `pwa/patch_index.py`, which the Dockerfile runs as root at build time. Launch with `streamlit run asgi.py`, not `app.py`. The worker caches nothing (the app needs the live websocket). `pwa/make_icons.py` regenerates the icons.

## Data gotchas

- SDHL's API ignores almost every filter (position, home/away, opponent, last-N, age group), so the app never asks for them; it only uses team filtering and standings location. Its summary also lacks time on ice (`toi_seconds` is NULL for SDHL, so TOI/GP is blank) and has no all-time table. The full SDHL reference is `.claude/skills/shl-stats-api/references/sdhl.md`.
- Goalie stats on shl.se start 2006/07 (earlier seasons return empty lists); the all-time goalie page deliberately starts there. SDHL goalie data starts 2016/17. Goalies are ranked by SVS% only if shl.se's `ValidRanking` flag was true in some season; SDHL has no such flag and no minutes figure, so the app ranks SDHL goalies with at least 10 games in game (`SDHL_MIN_GOALIE_GPI` in `importer.py`, the smallest count shl.se ever flagged); this is a stand-in, not the official rule.
- Old seasons have no player uuid; `counts._player_key` joins id-less rows to the one player with the same name, so namesakes can merge.
- Player/goalie keys are only unique per (season, uuid, name, team); a traded player has one row per team.
- The titles page counts the regular-season table leader (rank 1) of closed seasons, not playoff champions.

## Repo notes

- The GitHub repo (`Dizzyobeah/shl_stats`) uses the SHA-256 object format; a SHA-1 local repo cannot push (`git init --object-format=sha256`).
- The container runs as non-root (uid 1000) with dependencies in `/opt/venv`; keep pip out of the final user's reach.
- macOS BSD `sed` needs `sed -i ''`.
