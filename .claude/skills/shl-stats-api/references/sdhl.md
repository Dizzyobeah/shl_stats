# SDHL (sdhl.se) statistics reference

The women's league (SDHL) runs on the same statistics platform as the SHL site, but its API is narrower. Everything here was tested against the live API in December 2026. Read `shl.md` for the SHL side; the common response shape is the same.

**The main difference: SDHL's API ignores almost every filter.** The SHL pages offer position, age group, home/away, opponent, last-N and outcome filters. On SDHL those parameters return exactly the same rows as no filter, on both active and finished seasons. Only the team filter works on player and goalie pages. Do not promise SDHL filters the API cannot apply; compute them from the rows instead, or say the filter is unavailable.

## Endpoint

```
GET https://www.sdhl.se/api/statistics-v2/stats-info/<resource>_<module>
    ?ssgtUuid=<season id>&moduleType=<module>&provider=impleo&state=<active|closed>&count=<n>[&teamUuid=…][&sortKey=…&invert=true]
```

- **Provider is `impleo`, not `statnet`.** With `statnet` SDHL returns HTTP 500 on every request. The reverse also holds: SHL returns 500 with `impleo`.
- Layout: `GET https://www.sdhl.se/api/statistics-v2/layout-info?statisticsType=players&currentLocale=en` returns one entry, provider `impleo`, with the season list, teams and season ids.
- Response shape matches SHL: a one-element list with `dataColumns`, `stats`, `totalCount`. `Player` and `Team` columns are placeholder `0`s on some modules; use `info.fullName` and `info.team.code`. The `Team` column is sometimes a real code (`"SKE"`) and sometimes `0`, so the script resolves both.
- `count=500` returns the full table for the players pages (about 240–270 rows, depending on season).
- Browser-like `User-Agent` is needed (the default urllib string is refused).

## Seasons and season ids

Regular-season ids from the layout (state = whether the season is still running):

| Season | Regular-season ssgtUuid | State |
|---|---|---|
| 2026/2027 | `mgmsaolpsm` | active |
| 2025/2026 | `n5mqrxbg0g` | closed |
| 2024/2025 | `qec-2HhvpcCWw` | closed |
| 2023/2024 | `qd0-2O1wDzzQm` | closed |
| 2022/2023 | `qbO-5Eadc4G0L` | closed |
| 2021/2022 | `qZm-AJyETlN3Z` | closed |
| 2020/2021 | `qYA-8rLLNPKnh` | closed |
| 2019/2020 | `qWY-71SgmFLC1` | closed |
| 2018/2019 | `qUw-7V0AIgfyC` | closed |
| 2017/2018 | `qTM-2Q3SwVv6w` | closed |
| 2016/2017 | `qRk-1FoTWOIql` | closed |
| 2014/2015 | `qQ9-2e1a12Cb6n` | closed (goalie data fails, see below) |

Gaps in the layout:
- **2015/2016 has no regular-season entry**, only a `qualdown` entry (`qRe-8DabfKfAU`). The layout also lists 2013/2014 only as `playoff` (`qQ9-8c5fPtAtM`). Team data for those years may exist under another id that the layout does not show; not tested. stats.swehockey.se has every season from 2011/12, see `swehockey.md`.
- Game types in the layout: `regular`, `playoff`, `qualdown`, `qualup`. Use `--game-type` in the script.

## Teams for 2026/27 (regular season, 10 teams)

| Code | Club |
|---|---|
| HV71 | HV71 |
| FBK | Färjestad BK |
| SDE | SDE Hockey |
| BIF | Brynäs IF |
| FHC | Frölunda HC |
| DIF | Djurgården Hockey |
| MoDo | MoDo Hockey |
| LHF/MSSK | Luleå Hockey/MSSK (one combined code) |
| SKE | Skellefteå AIK |
| LHC | Linköping HC |

Team uuids are per season. Get them with `shl_query.py --league sdhl --list-teams <season>`. Team codes can change between seasons (an earlier 2025/26 standings page showed `DAM` where 2026/27 shows `DIF`), so match by uuid when comparing seasons.

## Filters: what works

| Parameter | Works? | Evidence |
|---|---|---|
| `teamUuid` (team) | **yes** | 2026/27 players: all rows 243 → 27 HV71 rows |
| `sortKey` + `invert=true` (descending) | **yes** | 2024/25 players sorted by G desc returns the top scorer; asc returns 0-goal players |
| `location` (home/away) | **only on standings** | 2025/26 standings home ≠ all ≠ away (points differ). On players and goalies it is ignored. |
| `positionUuid` (F/D/GK) | **no, ignored** | D returns the same 243 rows |
| `status` (Junior/Rookie) and `ageGroup` | **no, ignored** | same rows |
| `outcome` (w/l/t) | **no, ignored** | same rows |
| `vsTeamUuid` (opponent) | **no, ignored** | same 243 rows |
| `lastX` (last N games) | **no, ignored** | same rows, on active and closed seasons |
| `ssgtUuid=All` (all-time) | **no, HTTP 500** | every variant tried |
| `dateFromAndTo` | not tried | the SHL version was unusable (500) |

The layout (`layout-info`) advertises fewer filters for SDHL than SHL: players and goalies show only `team`, standings show `location`, teams show none, and there is no games page. This matches the tests above.

## Pages

| Page (browser) | API module | Works? | Notes |
|---|---|---|---|
| Players `/game-stats/players/summary?count=25` | `players_summary` | yes | 14 columns: Rank, Player, Team, GP, G, A, TP, PIM, GWG, PPG, SOG, Plus, Minus, PlusMinus. `Rank` is `None` in the script output (placeholder). |
| Goalkeepers `/game-stats/goalkeepers/summary?count=25` | `goalkeepers_summary` | yes, from 2016/17 | Rank, Player, Team, GP, GPI, GA, GAA, W, T, L, SO, SVS, SVSPerc, MIP |
| Standings `/game-stats/standings/standings?count=25` | `standings_standings` | yes | Rank, Team, GP, W, OTW, L, OTL, G, GA, Diff, Points. `location=home|away` works. |
| Teams `/game-stats/teams/result` | `teams_result` | yes | Rank, Team, GP, W, L, G, GPG, GA, GAPG, OTW, OTL, SOW, SOL |
| Games | none | **no page** | the layout has no games filters and no `games_games` module |

### Players and other player modules (verified columns)

| Module | Columns |
|---|---|
| `players_summary` | Rank, Player, Team, GP, G, A, TP, PIM, GWG, PPG, SOG, Plus, Minus, PlusMinus |
| `players_point` | GP, TP, G, A, PPG, PPA, PPTP, SHG, SHA, SHTP |
| `players_strength` | GP, PPG, PPA, PPTP, SHG, SHA, SHTP |
| `players_penalty` | GP, PIM, Minor, Major, Misc, GM |
| `players_plusMinus` | GP, BkS, Hits, Plus, Minus, PlusMinus |
| `players_faceoff` | GP, FOW, FOL, FO, FOPerc |
| `players_shot` | GP, G, SOG, SGPerc, MS, SOGPerc |
| `players_defensive` | GP, BkS, Hits, Plus, Minus, PlusMinus. **Every player shows 0 BkS and 0 Hits in every season checked (2024–2026), so SDHL does not record these stats in this feed.** |
| `players_penaltyShot` | GP, SOPS, SOPSG, SOPSPerc |

Module names are the SHL ones minus the modules missing from SDHL's layout (`players_goal`, `players_timeOnIce`, `players_powerplay`, `players_penaltykilling`, `players_equalStrength`, `players_extendedMetrics`). The layout is the evidence here, not a test call, so treat TOI per game as **probably unavailable for SDHL** until checked. This matters if the site shows the same columns as SHL.

### Goalkeepers

| Module | Columns |
|---|---|
| `goalkeepers_summary` | Rank, Player, Team, GP, GPI, GA, GAA, W, T, L, SO, SVS, SVSPerc, MIP |
| `goalkeepers_shotAgainst` | GP, GPI, GA, SOGA, SVS, SVSPerc |

**Goalie coverage:** 2016/17 through 2026/27 return rows. 2014/15 and 2013/14 playoff return HTTP 500. Ranking: SDHL rows have no `ValidRanking` flag, and the feed has no minutes-played figure (MIP is always empty). Swehockey's goalie pages state the rule (over 40% of the team's game time) and carry the minutes, so the app takes the minutes from there and applies that rule (`swehockey.md`).

### Standings, teams

| Module | Columns |
|---|---|
| `standings_standings` | Rank, Team, GP, W, OTW, L, OTL, G, GA, Diff, Points |
| `teams_result` | Rank, Team, GP, W, L, G, GPG, GA, GAPG, OTW, OTL, SOW, SOL |
| `teams_goal` | GP, G, GPG, GA, GAPG, PPG, PPGA, SHGA, SHG, ENG, ENGA, GFG |
| `teams_powerplay` | GP, PPG, SHGA, PPOpp, PPPerc, PPTime |
| `teams_penaltyKilling` | GP, SHG, PPGA, PKOpp, PKPerc, PKTime |
| `teams_attendance` | GPHome, AttTotalHome, AttAvgHome, GPRoad, AttTotalRoad, AttAvgRoad, GP, AttTotalOverall, AttAvgOverall |
| `teams_penalty` | GP, PIM, Minor, Major, Misc, GM, MP |
| `teams_shotsForward` | GP, G, SOG, SEff, PPG, PPSEff |
| `teams_shotsAgainst` | GP, GA, SOGA, SVS, SVSPerc |
| `teams_faceoff` | GP, FO, FOW, FOL, FOPerc |
| `teams_penaltyShot` | GP, PSG, PSGA, SOW, SOL, SOPSG, SOPSGA |

The column lists were read from one call per module, so the lists are verified; the team-page modules were not all exercised beyond `teams_result`.

## Gotchas

- **Do not assume SHL filters.** Use `--league sdhl` and the script will refuse the unsupported ones (position, age group, home/away on players, opponent, last-N, all-time).
- **Provider mismatch gives 500, not an empty list.** Use `impleo` for SDHL and `statnet` for SHL.
- **An all-time table does not exist for SDHL.** Sum the seasons yourself (`--season` per year, then aggregate by player uuid).
- **Goalie stats start in 2016/17**, not in the 2013/14 founding season.
- **Team codes change between seasons** (see the Teams section). Match teams by uuid across seasons.
