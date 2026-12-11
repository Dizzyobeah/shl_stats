# stats.swehockey.se (Swedish Ice Hockey Association)

The federation's statistics site. Plain server-rendered HTML, no JSON API, no robots.txt. Checked December 2026. `swehockey.py` in this repo parses it; the importer uses it only to fill what shl.se/sdhl.se lack.

## Coverage and how it compares

| | SHL | SDHL |
|---|---|---|
| Seasons on the modern site | 2000-01 → now | 2011-12 → now (named "Riksserien Damer" until 2016) |
| Older seasons | `historical.stats.swehockey.se` (static HTML/PDF, 1999/2000-2011/12, different layout; not used) | none |
| Numbers vs the league site | identical where both cover a season (2025/26 skaters checked) | identical (2025/26 checked) |
| What it adds | goalies 2000/01-2005/06, cross-check of finals | goalie minutes (MIP) every season, seasons 2011/12-2015/16, finals, overtime results in standings (sdhl.se stores 0 OTW/OTL for some seasons, e.g. 2016/17) |
| What it lacks | player ids, TOI, hits, blocked shots | same |

## Navigation

Every page is keyed by a **series id**: one per season × series (regular season, SM playoffs, play-out, qualifiers). URLs: `/<Section>/<Page>/<series id>`.

- First `<select>` on any series page: the league's seasons (`2026-27` … `2000-01`, then `Cups`). Each option links to *some* series of that season (sometimes the playoffs, e.g. SDHL 2015-16 links "SM-slutspel Damer").
- Second `<select>` on that season page: the season's series. Names by era:
  - Regular: `SHL`, `Elitserien` (old SHL), `SDHL`, `Riksserien Damer` / `Riksserien`.
  - Playoffs: `SM-slutspel SHL`, `SM-slutspel SDHL`, `SM-slutspel Damer`, `SM-slutspel`, and `SM slutspel` (2020/21 SHL, no hyphen).
  - Others: `Play Out SHL`, `Play Off till SDHL`, `Kval till Elitserien`, `Kval till Riksserien`, `AllEttan Damer`.
- A season with only one series (SHL 2019/20: playoffs cancelled) has no series menu; the second `<select>` is then the Games/Players/Teams menu. The page's `<h1>` names the series.
- Entry points that list every season: SHL `/ScheduleAndResults/Overview/18263`, SDHL `/ScheduleAndResults/Overview/18267`.

Known ids (2025-26): SHL regular 18263, playoffs 19791; SDHL regular 18267, playoffs 19874. Current: SHL 20961, SDHL 20960.

## Pages

| Page | Path | Content |
|---|---|---|
| Players By Team | `/Teams/Info/PlayersByTeam/<id>` | **Every** skater and goalie, one section per team, opened by `<a id="Team name">`. Use this, not the leader pages, for complete data. |
| Standings | `/ScheduleAndResults/Standings/<id>` | Total table, then Home and Away tables. Blank spacer rows split groups. |
| Overview | `/ScheduleAndResults/Overview/<id>` | Playoffs: rounds with series scores, then every game (date, venue, `Home - Away`, score, periods, attendance). |
| Scoring / goalie leaders | `/Players/Statistics/ScoringLeaders/<id>`, `LeadingGoaliesSVS/<id>`, `GoalScoringLeaders`, `AssistLeaders`, `PlusMinusLeaders`, `FaceOffLeaders`, `PowerplayLeaders`, … | **Top 25 only**, no paging parameter. Short team codes of Swehockey's own (`FRÖ`, `MoDo`, `SKE`), which differ from sdhl.se's (`FHC`). |
| Team stats | `/Teams/Statistics/ScoringAndGoalkeeping/<id>`, `PowerplayAndPenaltyKilling`, `Attendance`, `Faceoffs`, … | per team |

### Columns

- Players By Team, skaters (21): `Rk No Name Pos GP G A TP PIM + - +/- GWG PPG SHG SOG SG% FO+ FO- FO FO%`.
- Players By Team, goalies (15): `Rk No Name GPT GKD GPI MIP GA SVS SOG SVS% GAA SO W L`. `GPT` = the team's games, `GKD` = games dressed (the league sites' `GP`), `GPI` = games in, `MIP` = `minutes:seconds` played.
- Standings: `RK Team GP W T L GF:GA (GD) GD TP OTW OTL GWSW GWSL`. `W`/`L` are regulation results; `T` counts games decided in overtime or shootout, split into `OTW`/`OTL` (overtime) and `GWSW`/`GWSL` (shootout). In the app's schema: `otw = OTW + GWSW`, `otl = OTL + GWSL`.
- Names are `Last, First` (`Holopainen, Elisa`); the league sites use `First Last`. Teams are full names (`Frölunda HC`, `HV 71`, `Linköpings HC` in older seasons, `AIK IF` in 2014-15).

## Goalie ranking rule

`LeadingGoaliesSVS` states it: "Only goalies who participated more than 40% of their teams total game time will be included in the ranking." Ranked rows have a number in `Rk`, others a blank. Taking a team's game time as the sum of its goalies' `MIP` reproduces the ranked set exactly (SDHL 2025/26: 11 of 11).

## Gotchas

- **Read the champion from the series rows, not the games.** In the playoff Overview's "Schedule and Results", each series is a `<td class="... cupGameTeams">A - <strong>Winner</strong></td>` followed by `<td><b>wins - wins</b></td>`, under a round heading (`<b> Final </b>`, `Semifinal 1 (SF1)`, …). The game list under each series is unreliable on old pages: it repeats the series' team order for every game while the score follows the real home team (SHL 2011/12), so per-game winners come out wrong. The "Finals" bracket block above has three layouts; also avoid it. These rows exist from 2011/12 (SDHL) and on modern SHL pages; older SHL pages have none.
- SDHL 2019/20's final stopped after one game (COVID-19): the game list shows HV 71 1-0 Luleå, but there was no champion. SHL 2019/20 had no playoffs.
- Some old SHL playoff pages (2000/01, 2001/02, 2007/08-2009/10) list no games and no series rows.
- Names differ from the league sites: `**` after the first name marks a player who changed teams (`Mäkinen, Eveliina**`); Swehockey drops accents (`Svejdova`); it uses current married names where sdhl.se keeps the old one (Mäkinen/Suonpää, Jansson/Van Noort); and a traded player has one row per team where sdhl.se may have one combined row. Match on names without accents, then on team plus games played.
- Pages are large (Players By Team ~0.9 MB); pause between requests.
