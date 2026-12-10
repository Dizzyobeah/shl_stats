# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Streamlit app over SHL/Elitserien history (1975/76 → now), fed from shl.se's StatNet JSON API into PostgreSQL. Pages: animated bar-chart race of cumulative seasons per team, league titles, and top players/goalies (all time and current season). Deployed with Dokploy from `docker-compose.yml`.

## Commands

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # dev env (pytest, psycopg, streamlit)
.venv/bin/python -m pytest tests -q                                      # all tests (pure functions, no DB needed)
.venv/bin/python -m pytest tests -q -k test_careers                      # single test

# Local Postgres, then the two processes (they only talk through the database):
docker run -d --name hockey-pg -e POSTGRES_PASSWORD=pw -e POSTGRES_DB=hockey -p 55432:5432 postgres:17-alpine
export DATABASE_URL=postgresql://postgres:pw@localhost:55432/hockey
.venv/bin/python importer.py                                             # first run loads everything (~2 min), then sleeps 24h between refreshes
.venv/bin/python pwa/patch_index.py                                        # once per venv: adds the PWA tags to Streamlit's index.html
.venv/bin/streamlit run asgi.py --server.port 8765 --server.headless true

docker build -t hockey-stats .                                           # one image, two roles
```

`importer.py` blocks forever by design; for a one-off load call `importer.sync(conn)` from a script instead. Headless-Chrome/puppeteer checks against the running app must run with the sandbox disabled (see user memory).

## Architecture

**Two containers, one image** (`docker-compose.yml`): `importer` (`python importer.py`) is the only thing that talks to shl.se and writes data; `app` (Streamlit) only reads Postgres. The web side shows a "loading" message (`ui.ready()`) until the importer has stored the first standings. The web service must stay named `app`: the Dokploy domain is attached to that service name.

**Data flow**: `schema.sql` (idempotent, applied by `importer.main` via `db.init`) → `importer.py` → tables `season`, `team` (logo bytea + brand colour), `standing`, `player_stat`, `goalie_stat` → `db.py` row loaders → pure functions in `counts.py` (`race`, `titles`, `careers`, `goalie_careers`, `team_assets`) → pages. No JSON/data files exist or may be baked into the image.

**Importer specifics** (`importer.py`):
- The season list is discovered from the standings page's minified `window.__INITIAL_STATE__` IIFE (`parse_seasons`: zip params with args, regex over records; names may contain `$`). The `season` table is also seeded in `schema.sql`. A season flipping `active`→`closed` gets its final table fetched first, then closed.
- API base `https://www.shl.se/api/statistics-v2`: `league-standings?ssgtUuid=`, `stats-info/players_summary` and `stats-info/goalkeepers_summary` (`moduleType=summary&count=5000&provider=statnet&state=closed`). `info.teamId` is the stable club id across renames.
- Closed seasons already stored are skipped; only the active season is re-fetched daily. Logos are downloaded once; brand colour is picked from the SVG (`brand_colour`), hand-fixable with `UPDATE team SET colour=…`.

**Pages**: `app.py` is only the `st.navigation` router. `race_page.py` injects JSON into `race.html` (custom SVG + requestAnimationFrame chart, sized from the iframe/window, rows rescale as teams enter) and shows it with `st.iframe`; `titles_page.py` renders an HTML/CSS bar list in an iframe; both use `ui.fit_iframe()` (CSS overrides for Streamlit's fixed 600px iframe wrapper, phone breakpoint at 640px). The four player/goalie pages are thin wrappers over `leaders.py`.

## PWA

Streamlit has no built-in PWA support (1.68 ships no manifest link or service worker). The app is installable via `asgi.py`: `st.App("app.py", routes=[...])` serves `pwa/manifest.webmanifest`, `sw.js` and the icons at the site root (the worker must live at `/` to control `/`). The manifest `<link>` and worker registration are injected into Streamlit's own `static/index.html` by `pwa/patch_index.py`, which the Dockerfile runs as root at build time. Launch with `streamlit run asgi.py`, not `app.py`. The worker caches nothing (the app needs the live websocket). `pwa/make_icons.py` regenerates the icons.

## Data gotchas

- Goalie stats on shl.se start 2006/07 (earlier seasons return empty lists); the all-time goalie page deliberately starts there. Goalies are ranked by SVS% only if shl.se's `ValidRanking` flag was true in some season; others are listed unranked.
- Old seasons have no player uuid; `counts._player_key` joins id-less rows to the one player with the same name, so namesakes can merge.
- Player/goalie keys are only unique per (season, uuid, name, team); a traded player has one row per team.
- The titles page counts the regular-season table leader (rank 1) of closed seasons, not playoff champions.

## Repo notes

- The GitHub repo (`Dizzyobeah/shl_stats`) uses the SHA-256 object format; a SHA-1 local repo cannot push (`git init --object-format=sha256`).
- The container runs as non-root (uid 1000) with dependencies in `/opt/venv`; keep pip out of the final user's reach.
- macOS BSD `sed` needs `sed -i ''`.
