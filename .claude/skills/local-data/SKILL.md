---
name: local-data
description: Get real hockey data into the local development database and understand why a page is empty. Use this whenever a page says "No games recorded yet", a league's players or goalies table is empty, a new season or stage is missing, the local Postgres container needs starting or resetting, or the user asks to load, refresh or re-import a league (SHL, SDHL, HockeyAllsvenskan, Hockeyettan, NDHL, U19 Dam) for local development or a visual check. Also use it when a schema change or migration needs the data fetched again.
---

# Local data for development

The app reads one PostgreSQL database that is filled by the importer. A fresh local database has no rows, so a page can look broken when it only has no data. Check the data before you check the code.

## The database

The local Postgres is the Docker container `hockey-pg`, port 55432. Start it once; it keeps its data across restarts.

```bash
docker ps -a --filter name=hockey-pg --format '{{.Names}} {{.Status}}'          # exists?
docker start hockey-pg                                                           # if it exists but is stopped
docker run -d --name hockey-pg -e POSTGRES_PASSWORD=pw -e POSTGRES_DB=hockey -p 55432:5432 postgres:17-alpine   # if it does not
export DATABASE_URL=postgresql://postgres:pw@localhost:55432/hockey
```

Query it directly to see what is loaded:

```bash
docker exec hockey-pg psql -U postgres hockey -Atc "select league, count(*) from player_stat group by 1 order by 1"
docker exec hockey-pg psql -U postgres hockey -Atc "select league, max(name) from season group by 1 order by 1"
```

## Symptom to cause

| The page shows | Cause | Fix |
|---|---|---|
| "No games recorded yet" on a player page, or an empty players or goalies table | no `player_stat` / `goalie_stat` rows for that league | `refresh.py <league>` (below) |
| An empty season list, or the latest season is missing | no `season` rows, so the league was never imported | queue a full refresh (below) |
| Old or empty data after a load | the Next.js cache holds the old answer | restart `next start` and `rm -rf web/.next/cache` (see `visual-check`) |
| Rows in the database but a page still empty | the API reads a different league key | check the key in `web/src/generated/menu.json` |

## Load player and goalie stats for one or more leagues

```bash
.venv/bin/python .claude/skills/local-data/scripts/refresh.py sdhl hockeyallsvenskan
```

This runs `Importer.refresh_summaries` in the foreground, so it can take minutes per league. Closed stages are fetched once and then marked as loaded, so running it again only fetches what is new. Leagues that have their own API (SHL, SDHL) and the Swehockey-only ones (HockeyAllsvenskan, Hockeyettan, NDHL, U19 Dam) all go through the same call.

## Full refresh (tables, games, logos, profiles)

`refresh.py` loads only the player and goalie stats. A complete league refresh is queued for the importer worker:

```bash
.venv/bin/python importer.py queue sdhl        # queues one job per league; a running worker does the work
```

Queueing does nothing by itself: a worker must be running (`.venv/bin/python importer.py`, which blocks forever by design). For a one-off load without a worker, `Importer.connect().import_league("shl")` from a script does the whole refresh in the foreground.

## Gotchas

- **The local database is not production.** Locally loaded rows do not show what the deployed site has. Say so when you report a visual check.
- **Swehockey leagues have no player ids and no club pages.** Their empty-looking player pages can be correct for a season the site has no stats for. Check `web/src/generated/menu.json` and the season list before you assume a bug.
- **A season the API cannot serve** (SDHL 2014/15 returns HTTP 500 for players and goalies) is logged and skipped, not an error for the whole league. Its page is supposed to be empty.
- **Schema changes that need data again** are migrations that delete the `loaded` markers. After one, refresh the affected leagues; see CLAUDE.md, "Schema changes".
- **Do not put a load in `schema.sql`.** It runs on every start. Loads are either `refresh.py` or the importer's queue.

## Reference

The data model is in CLAUDE.md (Architecture, Data flow). The sources of each league are in `.claude/skills/shl-stats-api/references/`.
