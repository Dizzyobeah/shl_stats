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

## Other competitions (HockeyAllsvenskan, Hockeyettan, NDHL, U19 Dam)

The same site and the same page layouts serve every competition of the federation, so `Swehockey.players`, `standings` and `schedule` (and the page parsers behind them) work on any series id. Only the ids and the series names differ. The app does not import these competitions; this is how to get their data. Checked December 2026 (2026-27 is the running season).

| Competition | Entry id (2026-27) | Seasons on the site | Series of a season (names vary by era) |
|---|---|---|---|
| HockeyAllsvenskan (men, tier 2) | 20962 (`/ScheduleAndResults/Overview/20962`) | 2004-05 → now (23) | `HockeyAllsvenskan` (regular), `Slutspel HockeyAllsvenskan` (2026-27: 22156), `Play Out HockeyAllsvenskan` (22157). 2025-26: regular 18266, playoffs 19979, play-out 19978. |
| Hockeyettan (men, tier 3) | 21041 (`/ScheduleAndResults/Schedule/21041`; its 2025-26 Overview page has no menus) | 2011-12 → now (16) | The entry id is the **parent** of two groups: `Hockeyettan Norra` 21043, `Hockeyettan Södra` 21044, then `Slutspel Hockeyettan` 22422 and `Play Out Hockeyettan` 22424. 2025-26: parent 18264, groups 18270/18271, `Hockeyettan Slutspel Norra/Södra` 19817/19818, plus `Kvalserien Norra/Södra/Västra/Östra till Hockeyettan` 20267-20270. |
| NDHL (women, tier 2; `Dam HockeyAllsvenskan` before the rename) | Norra 20958, Södra 20959 | 2021-22 → now (6) | One id per group. 2025-26: Norra 19820, Södra 19821, `Dam HockeyAllsvenskan Slutspel` 19822. 2021-22 also had `Förkval inför play off till SDHL`. |
| U19 Dam Nationell (women, juniors) | Norra 21000, Södra 21001 | 2021-22 → now (6) | One id per group. The season menu of 2025-26 links the playoffs (`U19 SM Slutspel`, 20411); its series menu then has no other series, so the regular-season ids come from the season's own pages. |

How to get a competition's ids: open any of its pages, read the first `<select>` (every season, one id each, `Cups` = -1 is not a season), then open a season page and read the series `<select>` (`_selects(page)[1]` in `swehockey.py`). A season's menu entry may point at its playoffs, so always read the series list from the season page, as for SHL/SDHL above.

### What each series serves

All 200-OK pages below were checked on each of the four series. Rows are server-rendered; `Contacts` and `Live` render empty without JavaScript (nothing to parse).

| Page | Path | Notes |
|---|---|---|
| Schedule | `/ScheduleAndResults/Schedule/<id>` | Round, date and time, `Home - Away`, result linked to `/Game/Events/<game id>`, period scores, spectators, venue. **Hockeyettan adds a trailing `Group` column** (Norra/Södra) and the parent id lists both groups (372 games on 21041 vs 43 on 21043), so `swehockey.schedule` drops that cell before it reads the venue. Played games only have a result link. |
| Standings | `/ScheduleAndResults/Standings/<id>` | Same columns as above (`RK Team GP W T L GF:GA GD TP OTW OTL GWSW GWSL`). **Hockeyettan's parent id returns only Norra's table**: read Norra and Södra from 21043 and 21044. |
| Overview, `?name=ByRound` | `/ScheduleAndResults/Overview/<id>` | Results by date and the standings table in one page. HockeyAllsvenskan playoffs use the series rows described under Gotchas. |
| Players By Team | `/Teams/Info/PlayersByTeam/<id>` | Same 21 skater and 15 goalie columns. Hockeyettan's parent id returns **both groups** (1111 skaters, 112 goalies) while the group ids return one group each (538 and 52 for Norra). |
| Team roster | `/Teams/Info/TeamRoster/<id>` | One section per team: `No Name Birthdate Position L/R Height Weight Nationality / Club Youth club` (names are `Last, First`, birthdate `YYYY-MM-DD`, height cm, weight kg). Players By Team has no birthdates, so use this page for them. |
| Leader and team tables | `/Players/Statistics/<ScoringLeaders|GoalScoringLeaders|AssistLeaders|PlusMinusLeaders|DecisiveGoalLeaders|GWSLeaders|ScoringEfficiencyLeaders|PowerplayLeaders|ShorthandedLeaders|DefensemenLeaders|MostPenPlayers|LeadingGoaliesSVS|LeadingGoaliesGAA|LeadingGoaliesGWS|LeadingGoaliesGAGS>/<id>`, `/Teams/Statistics/<ScoringAndGoalkeeping|PowerplayAndPenaltyKilling|Faceoffs|FairPlay|ShorthandedGoals|Attendance|LeadingTrailing|ScoreTrailFirst|GoalForAgainst|WonPeriods>/<id>` | Leader pages are top 25 only. HockeyAllsvenskan also has `JuniorLeaders` and `LeadingJuniorGoalies`. Team tables list every team. |
| Hockeyettan stats | the same paths | Hockeyettan's menu only lists Live and Schedule, but Players By Team, Standings, TeamRoster and the stats pages answer for its ids too. |

### Using the importer's parsers on them

```python
from swehockey import Swehockey
s = Swehockey()                          # pauses 1 s between requests
skaters, goalies = s.players(20962)      # HockeyAllsvenskan 2026-27: 421 skaters, 43 goalies
table = s.standings(21043)               # Hockeyettan Norra; 21044 for Södra
games = s.schedule(21041)                # both groups; GameRecord(game_uuid='swe:<game id>', ...)
```

Teams are full club names (`Asplöven Haparanda Hockey Förening`, `IF Sundsvall Hockey`) or short codes (`AIK`, `LIF`), with no ids, so a club is told apart by name. Goalie rows set `ranked=False` until `mark_ranked` is applied; these competitions have no league-site data to fall back on.
