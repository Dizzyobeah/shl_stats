# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Streamlit app over two leagues, SHL/Elitserien (men, 1975/76 → now) and SDHL (women, 2011/12 → now; Riksserien until 2016), fed from the shl.se and sdhl.se statistics JSON APIs into PostgreSQL, with gaps filled from stats.swehockey.se. Sidebar menus pick the league and regular season/playoffs; every page shows the same statistics for the league: animated bar-chart race of cumulative seasons per team, SM champions (or regular-season winners), and top players/goalies (all time and current season). Deployed with Dokploy from `docker-compose.yml`.

## Commands

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # dev env (pytest, psycopg, streamlit)
.venv/bin/python -m pytest tests -q                                      # all tests (pure functions, no DB needed)
.venv/bin/python -m pytest tests -q -k test_skater_careers               # single test

# Local Postgres, then the two processes (they only talk through the database):
docker run -d --name hockey-pg -e POSTGRES_PASSWORD=pw -e POSTGRES_DB=hockey -p 55432:5432 postgres:17-alpine
export DATABASE_URL=postgresql://postgres:pw@localhost:55432/hockey
.venv/bin/python importer.py                                             # empty database: loads both leagues (hours for game logs); later starts load nothing they have
.venv/bin/python pwa/patch_index.py                                        # once per venv: adds the PWA tags to Streamlit's index.html
.venv/bin/streamlit run asgi.py --server.port 8765 --server.headless true

docker build -t hockey-stats .                                           # one image, two roles
```

`importer.py` blocks forever by design; for a one-off load call `Importer.connect().sync()` from a script instead. Headless-Chrome/puppeteer checks against the running app must run with the sandbox disabled (see user memory).

## Engineering rules

Work test-first (red, green, refactor), keep it DRY, and model data and behaviour as reusable dataclasses and classes: see `.claude/rules/engineering.md`. Test doubles live in `tests/fakes.py`.

## Architecture

**Two containers, one image** (`docker-compose.yml`): `importer` (`python importer.py`) is the only thing that talks to shl.se, sdhl.se and stats.swehockey.se and writes data; `app` (Streamlit) only reads Postgres. The web side shows a "loading" message (`ui.ready()`) until the importer has stored the first standings. The web service must stay named `app`: the Dokploy domain is attached to that service name.

**Data flow**: `schema.sql` (idempotent, applied by `Importer.connect` via `db.init`) → `importer.py` (`Importer`, with `league_site.py` and `swehockey.py` as its sources and `models.py` for the rows it stores) → tables `season`, `team` (logo bytea + brand colour + `team_uuid`), `standing`, `player_stat`, `goalie_stat`, `game`, `player` (bio + portrait url), `skater_game`/`goalie_game` (+ `game_log_done`) → `db.Store` (every SQL statement) → pure classes in `counts.py` (`Race`, `Title`, `SkaterBook`/`GoalieBook`, `TeamAsset`, `TeamMatcher`) and `playoff.py` (`Playoff`) → `views.py` (`Theme`, `LeaderSpec`, `SkaterTable`/`GoalieTable`, `TitleChart`, no Streamlit) → pages. No JSON/data files exist or may be baked into the image.

**Leagues**: `season`, `standing`, `player_stat` and `goalie_stat` carry a `league` column (`'shl'` or `'sdhl'`) and are keyed by it, because both leagues use season names like `2025/2026`. `team` is keyed by `team_id` alone (the ids differ between leagues). Every `Store` method that reads a league's data takes a league. The page menu lives in `app.py` (`st.sidebar.selectbox`, key `league_label`); pages read it through `ui.league()`. The schema upgrade for databases created before the column existed is a guarded `DO` block at the end of the table definitions in `schema.sql`; it keeps all existing rows as `shl`.

**Stages and sources**: `player_stat`/`goalie_stat` also carry `stage` (`'regular'` or `'playoffs'`, in the unique key); the second sidebar menu (key `stage_label`, `ui.stage()`) picks it for the top players/goalies pages. The league sites are primary: the regular and playoff ids (`season.ssgt`, `playoff_ssgt`) come from their season lists. stats.swehockey.se (`swehockey.py`, HTML parsing, reference in `.claude/skills/shl-stats-api/references/swehockey.md`) only fills what they lack, never storing a row twice: `Importer.fill_from_swehockey` (gaps described by `StatGaps`) inserts skaters/goalies for a season and stage the site has none of (SHL goalies 2000/01-2005/06, SDHL 2011/12-2015/16) and fills SDHL goalie minutes; `swehockey_standings` supplies tables the site lacks; Swehockey rows have no player uuid and flipped names (`Last, First` → `First Last`), and team codes learned from the same season's site rows (`swehockey.TeamCodes`). Swehockey series ids are `season.swe_regular`/`swe_playoff` (`discover_swehockey`). `season.champion_id` is the SM final's winner (`Importer.update_champions` → `ChampionFinder`: shl.se's playoff games via `playoff.Playoff.final` for SHL, skipping a bronze match; Swehockey's "Final" series row via `swehockey.final` for SDHL and for SHL seasons whose games shl.se lists without names or with codes; names matched to a club by `counts.TeamMatcher`), set only once `playoff_state` is closed; `NO_CHAMPION` lists stopped finals. The second guarded `DO` block in `schema.sql` adds these columns to older databases.

**Importer specifics** (`importer.py`):
- `models.LEAGUES` holds each league's site, provider and series (`League`); `league_site.LeagueSite` is the client for one league's API (HTTP client injectable). SHL's season list is discovered from the standings page's minified `window.__INITIAL_STATE__` IIFE (`league_site.parse_seasons`: zip params with args, regex over records; names may contain `$`); SDHL's comes from `layout-info` (`LeagueSite.layout_seasons`). The SHL `season` rows are also seeded in `schema.sql`. A season flipping `active`→`closed` gets its final table fetched first, then closed.
- API base `https://www.shl.se/api/statistics-v2` (`provider=statnet`) and `https://www.sdhl.se/api/statistics-v2` (`provider=impleo`; `statnet` returns HTTP 500 on SDHL and vice versa). Both use `league-standings?ssgtUuid=` and `stats-info/players_summary`, `goalkeepers_summary` (`moduleType=summary&count=5000`). SDHL's feed reports zero hits and blocked shots for every player, so those are stored as NULL (not zero), and its summary has no time on ice. `info.teamId` is the stable club id across renames.
- A season the API cannot serve (SDHL 2014/15 returns HTTP 500 for players and goalies) is logged and skipped; it must not stop the other seasons.
- **Startup and restarts** (`Importer.run`): the full import (`sync`) runs only while `standing` is empty. After that a restart loads nothing it already has: the daily refresh (`daily`) runs only when `import_state.last_refresh` is a day old (`importer.refresh_due`, checked hourly). A closed season's stage is fetched once, then marked in `loaded` (stage + step `stats`/`games`/`champion`; a failed fetch is not marked, so it is retried). Active seasons are refreshed on every daily run. `schema.sql` back-fills `loaded` for existing rows. Logos are downloaded once; brand colour is picked from the SVG (`brand_colour`), hand-fixable with `UPDATE team SET colour=…`.

**Games, profiles, game logs** (`Importer.fill_team_uuids/import_games/import_profiles/import_game_logs`, run after the stats in `_finish`): `game` holds every game of a season and stage (`models.GameRecord`): SHL from shl.se's `games_games` (`LeagueSite.game_records`; clubs come as `teamUuid`, resolved to team ids through `team.team_uuid`, which `Standing` carries from the standings; `decidedIn` is `OT`/`SO`/`WO`), SDHL from Swehockey's `/ScheduleAndResults/Schedule/<series>` (`swehockey.schedule`; clubs matched by name with `TeamMatcher`, no overtime info). `player` comes from `athlete/profile-page` (`LeagueSite.profile`; works on both sites; `PlayerProfile` picks the ~320px portrait from the imgix `srcset`). Player game logs come from `athlete/playerProfile_seasonGameLog?season=<start year>` (`LeagueSite.game_log`, SHL only: `League.has_game_logs`; the `ssgtUuid` parameter is ignored there; skater and goalie rows have different columns); one request per player and season, closed seasons are stored once (`game_log_done`), the active one is re-fetched daily, so the first full run takes hours. Rows have no game uuid: a game is date + home + away.

**Pages**: `app.py` is only the `st.navigation` router. `race_page.py` injects JSON into `race.html` (custom SVG + requestAnimationFrame chart, sized from the iframe/window, rows rescale as teams enter) and shows it with `st.iframe`; `titles_page.py` renders `views.TitleChart` (an HTML/CSS bar list) in an iframe (SM champions via `Store.champion_rows`, or regular-season winners, both through `counts.Title.board`); both use `ui.fit_iframe()` (CSS overrides for Streamlit's fixed 600px iframe wrapper, phone breakpoint at 640px). The four player/goalie pages are one-line wrappers over `leaders.LeaderPage`, configured by a `views.LeaderSpec`; their tables are HTML (`views.CareerTable.html`, rendered with `st.html`, not a dataframe: a dataframe opens every link in a new tab, and an iframe's sandbox blocks same-window navigation) with one row per player, a portrait (`Foto`), and the name linked to the hidden `player_page.py` (`/player?league=…&id=<uuid>`, `views.player_link`; `players.py` draws `views.PlayerView`: bio, career per stage, season lines, game log). Click a header to sort. `team_games_page.py` shows one team's games of a season (`views.TeamGames`). Players without a uuid (older seasons) have no profile link.

## Design system

The spec is `DESIGN.md` (token names only, no hex values). Meta-style (photography-first, pill buttons, 16px cards, cobalt selection colour). Theme values live in `.streamlit/config.toml` (`[theme.light]`/`[theme.dark]`, so Streamlit's Settings menu offers Light/Dark/System) and are mirrored in `views.THEMES` for the chart iframes (`ui.theme()` reads `st.context.theme.type`, `Theme.css()` injects CSS variables; `race.html` and `titles_page.py` use only `var(--…)`, and `race_page.page` is cached per theme). `ui.style()` adds pill buttons and the `ss01/ss02` heading features. The spec gives token names without hex values, so those are our picks; Optimistic VF is proprietary, so only its fallback stack (Montserrat, Helvetica, Arial) is used. Team bar and logo colours come from the database and are never themed.

## PWA

Streamlit has no built-in PWA support (1.68 ships no manifest link or service worker). The app is installable via `asgi.py`: `st.App("app.py", routes=[...])` serves `pwa/manifest.webmanifest`, `sw.js` and the icons at the site root (the worker must live at `/` to control `/`). The manifest `<link>` and worker registration are injected into Streamlit's own `static/index.html` by `pwa/patch_index.py`, which the Dockerfile runs as root at build time. Launch with `streamlit run asgi.py`, not `app.py`. The worker caches nothing (the app needs the live websocket). `pwa/make_icons.py` regenerates the icons.

## Data gotchas

- SDHL's API ignores almost every filter (position, home/away, opponent, last-N, age group), so the app never asks for them; it only uses team filtering and standings location. Its summary also lacks time on ice (`toi_seconds` is NULL for SDHL, so TOI/GP is blank) and has no all-time table. The full SDHL reference is `.claude/skills/shl-stats-api/references/sdhl.md`.
- Goalie stats on shl.se start 2006/07 (Swehockey fills 2000/01-2005/06; nothing exists earlier); sdhl.se's start 2016/17 (Swehockey fills from 2011/12). Goalies are ranked by SVS% only if `valid_ranking` was true in some season: shl.se's `ValidRanking` flag for SHL site rows, otherwise Swehockey's stated rule (over 40% of the team's game time, from its minutes; `swehockey.mark_ranked`).
- Swehockey has the same numbers as the league sites where both cover a season. sdhl.se stores zero overtime wins/losses for some seasons (2016/17), Swehockey has them; the site's table is kept (sites are primary).
- Old seasons have no player uuid; `counts.CareerBook.key` joins id-less rows to the one player with the same name, so namesakes can merge.
- Player/goalie keys are only unique per (season, uuid, name, team); a traded player has one row per team.
- The titles page shows SM champions by default (SHL from 1975/76, SDHL from 2011/12); "Regular-season winners" counts the table leader (rank 1) of closed seasons.

## Repo notes

- The GitHub repo (`Dizzyobeah/shl_stats`) uses the SHA-256 object format; a SHA-1 local repo cannot push (`git init --object-format=sha256`).
- The container runs as non-root (uid 1000) with dependencies in `/opt/venv`; keep pip out of the final user's reach.
- macOS BSD `sed` needs `sed -i ''`.
