# SHL (shl.se) statistics reference

Reference for the shl.se statistics pages this project reads (the SDHL equivalent is `sdhl.md`): what each page is, the API behind it, and the filters it supports. Everything marked **verified** was tested against the live API (December 2026); **unverified** was read from the site's JavaScript only.

## How the pages map to the API

Each page is `https://www.shl.se/game-stats/<resource>/<module>?count=25` in the browser. The page loads its table from one API call:

```
GET https://www.shl.se/api/statistics-v2/stats-info/<resource>_<module>
    ?ssgtUuid=<season id>&moduleType=<module>&provider=statnet&state=<active|closed>&count=<n>[&filters…]
```

| Resource | Page | API module (`<resource>_<module>`) |
|---|---|---|
| Players | `/game-stats/players/summary` | `players_summary` |
| Teams | `/game-stats/teams/result` | `teams_result` |
| Games | `/game-stats/games/games` | `games_games` |
| Goalkeepers | `/game-stats/goalkeepers/summary` | `goalkeepers_summary` |
| Standings | `/game-stats/standings/standings` | `standings_standings` |

Standings also have their own simpler endpoint, used by `importer.py`: `GET /api/statistics-v2/league-standings?ssgtUuid=<id>`.

The response is a one-element list: `[{dataColumns, defaultSortKey, stats, provider, teams, games, seasonSeriesGameTypes, type, totalCount, players}]`. In `stats` rows the `Player`/`Team` columns are placeholder `0`s; identity is in `info` (`uuid`, `fullName`, `birthDate`, `position`, `team.{uuid,code,name,media}`, `teamId`). Seasons before ~2000 have no player `uuid`. An empty list `[]` means no data (not an error).

## Common parameters (all resources)

| Parameter | Values | Notes |
|---|---|---|
| `ssgtUuid` | season id, or `All` | One id per season × series × game type, see below. `All` returns the **all-time aggregate** for the resource (**verified** for players: Bremberg 773 GP / 581 TP on top), capped at 500 rows. |
| `moduleType` | the part after `_` in the module name | e.g. `summary`, `result`, `games`, `standings` |
| `provider` | `statnet` (default), `impleo` | `impleo` offers filters for players, teams, goalkeepers and standings only (no games). |
| `state` | `active`, `closed` | Whether the season is in progress. Either works for data; closed seasons accept both (**verified**). |
| `count` | integer | Page size. 5000 returns a whole single season (**verified**); `All` seasons is capped at 500. |
| `sortKey`, `invert` | column name, `true`/`false` | Sort by a column; `invert=true` is descending (**verified**, `sortKey=G&invert=true`). |
| `seriesGameTypeCode` | e.g. `SHL-regular` | Site sends it with `ssgtUuid=All`; the all-time query works without it too. |

### Season selector (the "season / series / game type" filters)

`ssgtUuid` comes from `GET /api/statistics-v2/layout-info?statisticsType=<players|teams|games|goalkeepers|standings>&currentLocale=<sv|en>`, which lists every season × series × game type with its `ssgtUuid` and the teams that played (`originalSeasonSeriesGameTypeTeams`). Only series `SHL` exists. Game types (statnet):

| Code | Name | Seasons |
|---|---|---|
| `regular` | Regular season | 52 (1975/76 → now) |
| `playoff` | Playoff | 51 |
| `qualdown` | Qualification relegation | 7 |
| `playin` | Play in game | 2 |

`importer.py` keeps only `SHL` + `regular` (`parse_seasons` reads the same list from the standings page's `window.__INITIAL_STATE__`).

## Shared filters

These work the same way on every resource unless the resource section says otherwise. All **verified** on players, goalkeepers, teams and standings unless marked.

| Filter (UI) | Query parameter | Values |
|---|---|---|
| Location | `location` | `all`, `home`, `away` |
| Outcome | `outcome` | `all`, `w`, `l`, `t` (`t` is empty when there are no ties) |
| Team | `teamUuid` | team uuid from `layout-info` (`teams[].uuid`), e.g. Brynäs `1ab8-1ab8bfj7N` |
| Vs team | `vsTeamUuid` | team uuid; stats only against that opponent |
| Last N games | `lastX` | integer, e.g. `3`, `5` |
| Date range | `dateFromAndTo` | **format unresolved**: the parameter name is the site's, but every format tried (comma, slash, ISO, epoch, `a - b`) returns HTTP 500. Not usable yet. |

Team uuids (default season): BIF `1ab8-1ab8bfj7N`, DIF `2459-2459QTs1f`, FBK `752c-752c12zB7Z`, FHC `087a-087aTQv9u`, HV71 `3db0-3db09jXTE`, IFB `4519-4519Rdei6`, LHC `41c4-41c4BiYZU`, LHF `1a71-1a71gTHKh`, MIF `8e6f-8e6fUXJvi`, ÖRE `82eb-82ebmgaJ8`, RBK `ee93-ee93uy4oW`, SKE `50e6-50e6DYeWM`, TIK `31d1-31d1NbSlR`, VLH `fe02-fe02mf1FN`. The set changes per season; read it from `layout-info`.

## Players

Page: https://www.shl.se/game-stats/players/summary?count=25 · API `players_*`

Extra filters:

| Filter | Query parameter | Values |
|---|---|---|
| Position | `positionUuid` | `F`, `D`, `GK` (**verified**; plain `position=` is ignored) |
| Age group | `status` | `Junior`, `Rookie` (`Junior` **verified**; `Rookie` returned empty this season). `ageGroup=` is ignored; the site renames it to `status`. |

Modules (tabs) and their columns:

| Module | Columns |
|---|---|
| `players_summary` | Rank, Player, Team, GP, TP, G, A, PIM, GWG, PPG, SOG, Hits, BkS, Plus, Minus, PlusMinus, TOI_GP, TPPG |
| `players_point` | Rank, Player, Team, GP, G, A, AFirsts, ASeconds, TP, PPG, PPA, PPTP, EQG, EQA, EQTP, SHG, SHA, SHTP, TOI_GP |
| `players_strength` | Rank, Player, Team, GP, G, A, TP, PPG, PPA, PPTP, SHG, SHA, SHTP |
| `players_goal` | Rank, Player, Team, G, GFG, GP, Trailing2, Trailing1, Tiedg, Leading1, Leading2, TOI_GP, ENG, GWG |
| `players_timeOnIce` | Rank, Player, Team, TOI_GP, TOI, GP, PPTOI_GP, SHTOI_GP, PPTOIPerc, SHTOIPerc |
| `players_powerplay` | Rank, Player, Team, GP, PPG, PPTOI_GP, PPTOI_PPPlus, PPSOG, PPA, PPTP, PPSW, PPSGPerc, PPPlus, PPMinus, PPPlusMinus, TOI_GP |
| `players_penaltykilling` | Rank, Player, Team, GP, SHG, SHA, SHTP, SHSOG, SHSW, SHPlus, SHMinus, SHPlusMinus, SHTOI_GP, SHTOI_SHMinus, TOI_GP |
| `players_equalStrength` | Rank, Player, Team, GP, ESG, ESA, ESTP, ESSOG, ESSW, ESPlus, ESMinus, ESPlusMinus, ESTOI_GP, TOI_GP |
| `players_penalty` | Rank, Player, Team, GP, PIM, EffPIM, PersPIM, OffPIM, Minor, Major, Misc, GM, MP, TOI_GP |
| `players_plusMinus` | Rank, Player, Team, GP, Plus, Minus, PlusMinus, PPPlus, PPMinus, PPPlusMinus, ESPlus, ESMinus, ESPlusMinus, SHPlus, SHMinus, SHPlusMinus, TOI_GP |
| `players_faceoff` | Rank, Player, Team, FOPerc, FO, FOW, FOL, OFOPerc, OFO, OFOW, OFOL, DFOPerc, DFO, DFOW, DFOL, FO_ViolationPerc, FO_Violations, GP, TOI_GP |
| `players_shot` | Rank, Player, Team, SGPerc, SOG, G, GP, PPSOG, SHSOG, MS, SOGPerc, TOI_GP |
| `players_defensive` | Rank, Player, Team, GP, Plus, Minus, PlusMinus, BkS, Hits, TOI_GP |
| `players_penaltyShot` | Rank, Player, Team, GP, PS, PSG, PSPerc, SO_PS, SO_PSG, SO_PSPerc, TOI_GP |
| `players_extendedMetrics` | (empty response) |

Used by this project: `players_summary` for every season (`importer.save_players`).

## Teams

Page: https://www.shl.se/game-stats/teams/result?count=25 · API `teams_*`

No extra filters beyond the shared ones (location, outcome, team, vsTeam, date, last).

| Module | Columns |
|---|---|
| `teams_result` | Rank, Team, GP, W, L, Leading, Trailing, G, GA, GFG, OTW, OTL, SOW, SOL, P_GP_format, GPG, GAPG, Points |
| `teams_goal` | Rank, Team, GP, G, GA, PPG, SHGA, SHG, PPGA, ENG, ENGA |
| `teams_powerplay` | Rank, Team, GP, PPG, SHGA, PPOpp, PPPerc, PPSOG, PPTime, STPerc |
| `teams_penaltyKilling` | Rank, Team, GP, SHG, PPGA, PKOpp, PKPerc, PPSOGA, PKTime, STPerc |
| `teams_attendance` | Rank, Team, GPHome, AttAvgHome, AttTotalHome, GP, AttAvgOverall, AttTotalOverall, GPRoad, AttAvgRoad, AttTotalRoad |
| `teams_penalty` | Rank, Team, GP, PIM, EffPIM, PersPIM, TeamPen, OffPIM, Minor, Major, Misc, GM, MP |
| `teams_shotsForward` | Rank, Team, GP, G, SOG, SEff, PPG, PPSOG, PPSEff, MS, SW, SIB, SS |
| `teams_shotsAgainst` | Rank, Team, GP, GA, SOGA, SVS, SVSPerc, MSA, SWA, BkS, SFA, SSA, Hits, PPSOGA |
| `teams_faceoff` | Rank, Team, GP, FO, FOW, FOL, FOPerc, OFO, OFOW, OFOL, OFOPerc, DFO, DFOW, DFOL, DFOPerc, FO_Violations, FO_ViolationsPerc |
| `teams_penaltyShot` | Rank, Team, GP, SOW, SOL, PS, PSG, PSA, PSSVS, SO_PS, SO_PSG, SO_PSPerc, SO_PSA, SO_PSSVS, SO_PSSVSPerc |
| `teams_extendedMetrics` | Rank, Team, GP, CF, CA, CF_Perc, CloseCF_Perc, FF, FA, FF_Perc, CloseFF_Perc, OnIceGoal_Perc, OnIceSvs_Perc, PDO |
| `teams_stoppage` | Rank, Team, GP, Freezes, FreezesAgainst, Icings, IcingAgainst, Offsides, OffsidesAgainst |

## Games

Page: https://www.shl.se/game-stats/games/games?count=25 · API `games_games`

Extra filters:

| Filter | Query parameter | Values |
|---|---|---|
| Decided in | `decidedIn` | `reg` (123), `ot` (22), `ps` (12) games in 2026/27 (**verified**) |
| Game status | `onlyEnded` | the site sends the filter values `all`/`played` as `onlyEnded`; **unverified**, no visible effect in testing |

`teamUuid` returns that team's games (**verified**: Brynäs 22), and then `outcome` and `location` are from that team's point of view (**verified**: `w` → 11, `home` → 10). Without a team, `location` and `outcome` do nothing useful.

| Module | Columns |
|---|---|
| `games_games` | DateTime, HomeTeam, GuestTeam, GameScore, Venue, Attendance (no `Rank`) |

This call is slow with `count=5000` (it timed out once).

## Goalkeepers

Page: https://www.shl.se/game-stats/goalkeepers/summary?count=25 · API `goalkeepers_*`

Extra filters: age group (`status=Junior`, **verified**). No position filter.

Data exists **only from 2006/07 onward**; earlier seasons return `[]` with every parameter combination tried. Rows have a `ValidRanking` flag (enough ice time to be ranked that season).

| Module | Columns |
|---|---|
| `goalkeepers_summary` | Rank, Player, Team, SVS, SVSPerc, GP, GPI, GA, GAA, W, T, L, SO, MIP (default sort `SVSPerc` desc) |
| `goalkeepers_result` | Rank, Player, Team, W, SOW, T, L, SOL, GP, GPI |
| `goalkeepers_strength` | Rank, Player, Team, GP, GPI, PPGA, PPSOGA, PPSVSPerc, SHGA, SHSOGA, SHSVSPerc, ESGA, ESSOGA, ESSVSPerc |
| `goalkeepers_shotAgainst` | Rank, Player, Team, GP, GPI, GA, MSA, SFA, SOGA, SVS, SVSPerc, SSGA, SSOGA, SSSVSPerc |
| `goalkeepers_penaltyShot` | Rank, Player, Team, GP, GPI, PSA, PSGA, PSSVS, PSSVSPerc, SO_PSA, SO_PSGA, SO_PSSVS, SO_PSSVSPerc |

Used by this project: `goalkeepers_summary` per season (`importer.save_goalies`).

## Standings

Page: https://www.shl.se/game-stats/standings/standings?count=25 · API `standings_standings` (and `league-standings`)

Extra filters: only the shared ones that apply to a table: `location` (home/away tables, **verified**), `lastX` (form table, **verified**), date range. Team and outcome filters were not tested here (they make little sense for a table).

| Module | Columns |
|---|---|
| `standings_standings` | Rank, Team, GP, W, OTW, L, OTL, G, GA, Diff, Points |

`league-standings` returns richer rows (`info.teamId`, `info.teamInfo.teamMedia` logo URL, `GP`, `W`, `OTW`, `L`, `OTL`, `G`, `GA`, `Points`, `Rank`) and is what the importer uses for every season.

## Other statistics endpoints found in the site's code (not used here)

`/api/statistics-v2/`: `athlete/profile`, `athlete/profile-page`, `athlete/seasonList`, `athlete/playerProfile_gameLog`, `athlete/playerProfile_seasonGameLog`, `featured/athlete/leaderboard`, `game-form`, `game-center/team-h2h`, `player-h2h`, `player-h2h-v2`, `team-page/overview-team-stats`, `team-page/stats-header`, `team-page/single-game-form`, `team/featured/stats-and-upcoming-game`. And `/api/sports-v2/`: `athlete-details`, `athletes/by-team-uuid`, `teams`, `all-teams`, `game-schedule`, `game-info`, `played-games`, `upcoming-games`, `today-games`, `latest-ssgt`, `game-series/by-ssgt`, `staffs`.
