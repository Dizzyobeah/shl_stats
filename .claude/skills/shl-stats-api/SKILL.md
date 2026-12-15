---
name: shl-stats-api
description: Query the statistics APIs behind shl.se (SHL / Elitserien, men, back to 1975/76) and sdhl.se (SDHL, women, back to 2013/14), plus stats.swehockey.se (the federation's HTML pages: SHL from 2000/01, SDHL from 2011/12, playoffs, goalie minutes; also HockeyAllsvenskan, Hockeyettan, NDHL and U19 Dam Nationell) - player, goalie, team stats, standings, game results, top scorers, career or all-time leaders, home/away or last-N-games form, stats against an opponent, season ids (ssgtUuid), or how a stats filter or URL parameter works. Use this whenever the user asks about SHL, Elitserien, SDHL or Swedish hockey numbers, even if they never mention the API. Also use it before writing any code that fetches from shl.se or sdhl.se, because the two leagues differ: SDHL ignores most filters and needs a different provider.
---

# SHL and SDHL statistics APIs

The statistics pages on shl.se and sdhl.se (`/game-stats/<resource>/<module>?count=25`) are thin views over one JSON endpoint each. Calling it directly gives every season the league has and the filters the page offers, if the league supports them.

**Pick the league first.** The two leagues are not interchangeable:

| | SHL (men) | SDHL (women) |
|---|---|---|
| Host | `https://www.shl.se/api/statistics-v2` | `https://www.sdhl.se/api/statistics-v2` |
| `provider` | `statnet` | `impleo` (`statnet` returns HTTP 500) |
| Seasons | 1975/76 to now | 2013/14 to now |
| Goalie data | from 2006/07 | from 2016/17 |
| Filters | almost all work | only team (and standings location) work |
| All-time table (`ssgtUuid=All`) | yes, capped at 500 rows | HTTP 500 |
| Games page | yes | none |
| Playoffs | game type `playoff`, 51 seasons | game type `playoff`, 11 seasons |
| Reference | `references/shl.md` | `references/sdhl.md` |

A third source, **stats.swehockey.se**, has the same numbers where they overlap but covers what the league sites lack: SDHL goalie minutes, SDHL 2011/12-2015/16 (Riksserien), SHL goalies 2000/01-2005/06, complete overtime results, finals. It is HTML only (no API, no player ids); see `references/swehockey.md`. This repo's app treats the league sites as primary and fills gaps from it.

When the user does not say which league, ask, or name both in the answer. Do not assume SHL.

```
GET <host>/stats-info/<resource>_<module>
    ?ssgtUuid=<season id>&moduleType=<module>&provider=<statnet|impleo>&state=<active|closed>&count=<n>[&filters]
```

## Fastest path: the bundled script

`scripts/shl_query.py` (standard library only) resolves season names and team codes, applies the right provider for the league, and prints a table, or raw rows with `--json`. It refuses filters the chosen league's API would silently ignore, so an unsupported request fails loudly instead of returning wrong rows.

```bash
# SHL (default)
python scripts/shl_query.py players_summary --season 2025/2026 --limit 10
python scripts/shl_query.py players_summary --all-time --limit 10
python scripts/shl_query.py players_summary --season 2025 --position D --sort G:desc --limit 5
python scripts/shl_query.py goalkeepers_summary --season 2024/2025 --team FBK
python scripts/shl_query.py games_games --team BIF --outcome w --decided-in ot
python scripts/shl_query.py standings_standings --last 5

# SDHL: only team filtering, sorting and standings location work
python scripts/shl_query.py --league sdhl players_summary --season 2025/2026 --sort G:desc --limit 10
python scripts/shl_query.py --league sdhl players_summary --season 2025/2026 --team SKE
python scripts/shl_query.py --league sdhl goalkeepers_summary --season 2025/2026 --limit 10
python scripts/shl_query.py --league sdhl standings_standings --season 2025/2026 --location home

python scripts/shl_query.py --league sdhl --list-seasons     # season names, game types, ssgt ids
python scripts/shl_query.py --list-teams 2025/2026           # SHL team codes and uuids
```

Run it from the skill directory, or give the full path. Anything without a flag goes through `--param key=value`, which the script does not check, so use it only when the league's reference file says the parameter works. If the user needs the data inside a program (for example the app in this repo, which uses `requests`), use the same URL shape in code instead of shelling out.

## Where the details live

- `references/shl.md`: SHL pages, modules and columns, the full filter table (verified and unverified), season selector, goalie qualification rule.
- `references/sdhl.md`: SDHL season ids, the 2026/27 team list, the filter table showing what SDHL ignores, module columns, goalie coverage gaps and gotchas.
- `references/swehockey.md`: stats.swehockey.se navigation (series ids, season and series menus), pages, columns, the official goalie ranking rule, and how its names and codes differ. Also the other competitions on the site: HockeyAllsvenskan (20962), Hockeyettan (21041, groups 21043/21044), NDHL (20958/20959) and U19 Dam Nationell (21000/21001), with their series ids, which pages serve data, and the Hockeyettan group quirks.
- `references/hockeyallsvenskan.md`: HockeyAllsvenskan's series menu tree for every season 2004/05-2026/27 (regular season, playoffs, finals, direct qualification to SHL, play out, qualification; the names changed with the format), the series ids, which ones the app reads, and the page quirks (older column layout, date printed once per day).
- `references/clubs.md`: the 22 district pages (`/District/<slug>`) with every club's name and logo, grouped by region (Syd, Väst, Öst, Norr) and landskap, and how the app uses them for the logos of Swehockey-only clubs.
- `references/club-pages.md`: each club's own page ("Till lagsidan" on the standings table), its `sports-v2/teams/<uuid>` data (founding, titles, address, contacts, staff, website), the squad and schedule endpoints, and why the team-page endpoints give only the current season (use the per-season `stats-info/teams_*` tables instead).

Read the league's file when the user asks for a specific module or filter you do not remember, or before you write code against that league.

## Gotchas that cost time before

- **Empty list is not an error.** `[]` means no data for those filters. SHL goalie stats start in 2006/07 and SDHL's in 2016/17. A server error (HTTP 500) is different: it usually means the provider or season is wrong, or the filter is unsupported.
- **Provider decides the league.** SDHL with `statnet`, or SHL with `impleo`, returns 500 on every request.
- **Career and all-time records have a second SHL endpoint.** `stats-info/recordPlayers_career?ssgtUuid=All&provider=statnet&seriesGameTypeCode=SHL-regular&sortKey=TP` is what shl.se's Records page uses: regular-season career totals, same rows as `players_summary` with `ssgtUuid=All` (verified: Bremberg 773 GP, 581 TP). Use `SHL-playoff` for playoff careers. SDHL has no all-time table: sum the seasons yourself.
- **Send a User-Agent.** shl.se answers 403 to the default urllib client string; the script sends a browser-like one. Very large `count` values can also get the response cut off; ask for only as many rows as you need.
- **`Player` and `Team` columns are placeholder zeros** on some modules. Names and team codes are in each row's `info` object (`fullName`, `team.code`, `uuid`). The script fills them in.
- **No player ids before about 2000 in SHL.** Merging a player across seasons by name can combine namesakes.
- **Season ids differ per game type and per league**, and team uuids are per season. Team codes can also change between seasons, so match teams by uuid when comparing.
- **Date range filter does not work** in SHL (`dateFromAndTo` returns HTTP 500 for every format tried). Use `lastX` or filter rows yourself.
- **Be polite.** Pause between calls when looping over seasons; one call per season returns the whole table with `count=5000`.

## When something does not match

If a result disagrees with what the site shows, check the state first (`active` vs `closed` season) and whether the page applies a default filter. SHL's own goalie ranking hides goalies without enough ice time via a `ValidRanking` flag on each row. SDHL rows have no such flag and no minutes; Swehockey states the rule (over 40% of the team's game time) and has the minutes to apply it.
