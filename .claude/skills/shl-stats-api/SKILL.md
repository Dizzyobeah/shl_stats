---
name: shl-stats-api
description: Query shl.se's statistics API (the tables behind shl.se/game-stats players, goalkeepers, teams, games and standings pages) for SHL / Elitserien data back to 1975/76. Use this whenever the user wants SHL or Swedish Hockey League numbers - player or goalie stats, team stats, standings, game results, top scorers, career or all-time leaders, home/away or last-N-games form, stats against a specific opponent, season ids (ssgtUuid), or asks how a shl.se stats filter or URL parameter works - even if they never mention the API. Also use it before writing any code that fetches from shl.se, so the filter names and gotchas are right the first time.
---

# shl.se statistics API

The statistics pages on shl.se (`/game-stats/<resource>/<module>?count=25`) are thin views over one JSON endpoint. Calling it directly gives every season since 1975/76 and every filter the page offers.

```
GET https://www.shl.se/api/statistics-v2/stats-info/<resource>_<module>
    ?ssgtUuid=<season id>&moduleType=<module>&provider=statnet&state=<active|closed>&count=<n>[&filters]
```

## Fastest path: the bundled script

`scripts/shl_query.py` (standard library only) resolves season names and team codes for you and prints a table, or raw rows with `--json`.

```bash
python scripts/shl_query.py players_summary --season 2025/2026 --limit 10
python scripts/shl_query.py players_summary --all-time --limit 10           # all-time table, capped at 500 rows
python scripts/shl_query.py players_summary --season 2025 --position D --sort G:desc --limit 5
python scripts/shl_query.py goalkeepers_summary --season 2024/2025 --team FBK
python scripts/shl_query.py games_games --team BIF --outcome w --decided-in ot
python scripts/shl_query.py standings_standings --last 5                    # form table
python scripts/shl_query.py --list-seasons       # season names, game types, ssgt ids
python scripts/shl_query.py --list-teams 2025/2026
```

Run it from the skill directory, or give the full path. Anything without a flag goes through `--param key=value`. If the user needs the data inside a program (for example the app in this repo, which uses `requests`), use the same URL shape in code instead of shelling out.

## Resources and modules

| Resource | Default module | Notes |
|---|---|---|
| players | `players_summary` | 15 modules (point, goal, timeOnIce, powerplay, faceoff, ...) |
| goalkeepers | `goalkeepers_summary` | data only from 2006/07 onward |
| teams | `teams_result` | 12 modules (goal, powerplay, attendance, shotsForward, ...) |
| games | `games_games` | slow with very large `count` |
| standings | `standings_standings` | `league-standings?ssgtUuid=` is a richer alternative |

The full module list with every column, and the filter tables, are in `references/resources.md`. Read it when the user asks for a specific module or filter you do not remember.

## Filters and their real parameter names

The site renames some of its own filters, so the obvious names are wrong. The ones that work:

- `location` = `all|home|away`; `outcome` = `all|w|l|t`; `lastX` = last N games
- `teamUuid`, `vsTeamUuid` take the team uuid, not the code (the script maps codes for you)
- `positionUuid` = `F|D|GK` (not `position`); `status` = `Junior|Rookie` (not `ageGroup`)
- `decidedIn` = `reg|ot|ps` (games); `sortKey` + `invert=true` for descending
- `ssgtUuid=All` returns the all-time aggregate for the resource

For games, `outcome` and `location` only mean something together with `teamUuid` (they are from that team's point of view).

## Gotchas that cost time before

- **Empty list is not an error.** `[]` means no data for those filters. Goalie stats do not exist before 2006/07, and no parameter combination changes that. Say so plainly, then still try to help: the Swedish Hockey Association's historical archive (`historical.stats.swehockey.se/<YYMM>/html/elitserien/`, e.g. `0304` for 2003/04, with leaderboard pages such as `page0012.html` for goalie SVS%) has older seasons. If you answer from it, label it as that source and not as shl.se data, and keep its qualification rule (goalies with few games are left out of the official ranking).
- **Career and all-time records have a second endpoint.** `stats-info/recordPlayers_career?ssgtUuid=All&provider=statnet&seriesGameTypeCode=SHL-regular&sortKey=TP` is what shl.se's Records page uses: regular-season career totals, same rows as `players_summary` with `ssgtUuid=All` (verified: Bremberg 773 GP, 581 TP). Use `SHL-playoff` for playoff careers.
- **Ties at a cutoff.** When asked for a top N, check whether the Nth place is tied (compare the sort column on rows N and N+1) and list every tied player, saying so, rather than silently cutting the list.
- **`Player` and `Team` columns are placeholder zeros.** Names and team codes are in each row's `info` object (`fullName`, `team.code`, `uuid`). The script fills them in.
- **No player ids before about 2000.** Merging a player across seasons by name can combine namesakes.
- **Season ids differ per game type.** Regular season, playoff, qualification and play-in each have their own `ssgtUuid`; `--game-type` selects one. Team uuids are per season too.
- **Date range filter does not work.** The parameter is `dateFromAndTo`, but every format tried returns HTTP 500. Use `lastX` or filter rows yourself.
- **Send a User-Agent.** shl.se answers 403 to the default urllib/requests-less client string; any custom `User-Agent` header (the script sends one) fixes it. Very large `count` values can also get the response cut off; ask for only as many rows as you need.
- **Be polite.** Pause between calls when looping over seasons; one call per season returns the whole table with `count=5000`.

## When something does not match

If a result disagrees with what shl.se shows, check the state first (`active` vs `closed` season) and whether the page applies a default filter (the site's own goalie ranking hides goalies without enough ice time via a `ValidRanking` flag on each row).
