# HockeyAllsvenskan: the series menu tree, season by season

Entry point `/ScheduleAndResults/Overview/20962` (any series page works: its first `<select>` lists the seasons, `2026-27` … `2004-05`, plus a
`Cups` entry whose value `-1` is not a link). Open a season's page and its **second** `<select>` (`menus[1]`) is the series menu; the third lists
the views of the chosen series (`Live`, `Overview`, `Schedule`, `Tot/H/A`, `By Round`; older seasons only the first three). Every series has its own
id and its own `Standings`, `Schedule`, `PlayersByTeam/<id>` pages. The series a season entry links to varies (2026-27 `HockeyAllsvenskan`, 2025-26 `Slutspel HockeyAllsvenskan`, 2024-25 `Play Out HockeyAllsvenskan`,
2020-21 `Play Out HA`, 2014-15 `HockeyAllsvenska finalen`, 2013-14 `Kval till HockeyAllsvenskan`) and so does its position in the menu, so find the
series by name in the menu, never by the entry's own name or position.

Series names changed with the format (`models.series_kind` classifies them; the app stores every season's menu in `swe_series` and shows it on the
*Series menu* page and the season page):

| Kind | Names seen |
|---|---|
| Regular season | `HockeyAllsvenskan` (2004/05: `Allsvenskan Norra`/`Södra` + `Forts.` + `SuperAllsvenskan`, not read) |
| Playoffs | 2020/21→ `Slutspel HockeyAllsvenskan`; 2017/18-2019/20 `HA Slutspelsserien`; 2014/15-2015/16 `Slutspelsserien`; 2016/17 `Slutspel inför Direktkval till SHL`; 2012/13-2013/14 `PlayOff-serien`; 2006/07-2009/10 `Playoff till Kvalserien` |
| Final | `HockeyAllsvenska finalen` (2014/15-2019/20, except 2016/17: `Final "HockeyAllsvensk Mästare"`) |
| Direct qualification to SHL | `Direktkval till SHL`, `Play Off inför direktkval` (`… till SHL` in 2015/16-2016/17) |
| Play out | `Play Out HockeyAllsvenskan` (2020/21 `Play Out HA`) |
| Qualification | `Kval till HockeyAllsvenskan` (2005/06-2015/16), `Förkval till Kvalserien` (2010/11-2011/12), `Kvalserien Norra till Allsv.` (2004/05) |

## What the app imports, per series

The importer reads every series of a season's menu that has players, goalies or games. Each kind is a stage of its own (`models.extra_series`,
`SweLeague.extra_kinds`): the regular season and playoffs come from `season.swe_regular`/`swe_playoff`, the others from `swe_series`.

| Stage | Series names (kind) | Players and goalies | Games (Schedule) | Standings |
|---|---|---|---|---|
| `regular` | `HockeyAllsvenskan` | `PlayersByTeam/<id>` | `ScheduleAndResults/Schedule/<id>` | `ScheduleAndResults/Standings/<id>` (the app's table) |
| `playoffs` | `Slutspel HockeyAllsvenskan`, `HA Slutspelsserien`, `Slutspelsserien`, `PlayOff-serien`, `Playoff till Kvalserien`, `Slutspel inför Direktkval till SHL` (2016/17) | same | same | not stored (`standing` has no stage) |
| `final` | `HockeyAllsvenska finalen`, `Final "HockeyAllsvensk Mästare"` (2016/17) | same | same | empty page, not stored |
| `direktkval` | `Direktkval till SHL` | same | same | empty page, not stored |
| `direktkval_playoff` | `Play Off inför direktkval` / `… till SHL` | same | same | empty page, not stored |
| `playout` | `Play Out HockeyAllsvenskan`, `Play Out HA` (2020/21) | same | same (empty for 2025/26) | empty page, not stored |
| `qualification` | `Kval till HockeyAllsvenskan`, `Förkval till Kvalserien`, `Kvalserien Norra till Allsv.` | same | same | `ScheduleAndResults/Standings/<id>`, 4-6 clubs, stored in `swe_table` (13 series, 2005/06-2015/16) |

Checked with a crawl of every non-regular, non-playoff series in the stored menus (78 series, 2005/06-2026/27). A season's direct-qualification
series and its play-off share clubs and players (13-20 player and team pairs in common, 2015/16-2018/19), so they are separate stages.
The 2019/20 direct-qualification pages are empty (no games that season) and the 2026/27 play-out page is empty (not played yet). Standings pages
are empty for finals, direct qualification and play-outs; the qualifiers' tables are stored in `swe_table`, the regular season's in `standing`.

Limits: the player page's career totals count the regular season and playoffs only (its season lines list every stage); the sidebar's *Games* menu lists every stage for every
league (an empty stage shows an empty table).

## The tree (id, name, kind; **bold** = read as regular season or playoffs)

### 2026/27

- **`20962` HockeyAllsvenskan** — Regular season ← regular season
- **`22156` Slutspel HockeyAllsvenskan** — Playoffs ← playoffs
- `22157` Play Out HockeyAllsvenskan — Play out

### 2025/26

- **`18266` HockeyAllsvenskan** — Regular season ← regular season
- **`19979` Slutspel HockeyAllsvenskan** — Playoffs ← playoffs
- `19978` Play Out HockeyAllsvenskan — Play out

### 2024/25

- `17570` Play Out HockeyAllsvenskan — Play out
- **`17571` Slutspel HockeyAllsvenskan** — Playoffs ← playoffs
- **`15986` HockeyAllsvenskan** — Regular season ← regular season

### 2023/24

- `15783` Play Out HockeyAllsvenskan — Play out
- **`15784` Slutspel HockeyAllsvenskan** — Playoffs ← playoffs
- **`14678` HockeyAllsvenskan** — Regular season ← regular season

### 2022/23

- `14519` Play Out HockeyAllsvenskan — Play out
- **`14520` Slutspel HockeyAllsvenskan** — Playoffs ← playoffs
- **`13470` HockeyAllsvenskan** — Regular season ← regular season

### 2021/22

- `13331` Play Out HockeyAllsvenskan — Play out
- **`13332` Slutspel HockeyAllsvenskan** — Playoffs ← playoffs
- **`12320` HockeyAllsvenskan** — Regular season ← regular season

### 2020/21

- `12269` Play Out HA — Play out
- **`12268` Slutspel HockeyAllsvenskan** — Playoffs ← playoffs
- **`11449` HockeyAllsvenskan** — Regular season ← regular season

### 2019/20

- `10334` Direktkval till SHL — Direct qualification to SHL
- `10335` Play Off inför direktkval — Direct qualification to SHL
- **`10333` HockeyAllsvenskan** — Regular season ← regular season
- `10337` HockeyAllsvenska finalen — Final
- **`10336` HA Slutspelsserien** — Playoffs ← playoffs

### 2018/19

- `9428` Direktkval till SHL — Direct qualification to SHL
- `9427` Play Off inför direktkval — Direct qualification to SHL
- **`9168` HockeyAllsvenskan** — Regular season ← regular season
- `9425` HockeyAllsvenska finalen — Final
- **`9426` HA Slutspelsserien** — Playoffs ← playoffs

### 2017/18

- `9066` Direktkval till SHL — Direct qualification to SHL
- `9063` Play Off inför direktkval — Direct qualification to SHL
- **`8122` HockeyAllsvenskan** — Regular season ← regular season
- `9062` HockeyAllsvenska finalen — Final
- **`9064` HA Slutspelsserien** — Playoffs ← playoffs

### 2016/17

- `7979` Direktkval till SHL — Direct qualification to SHL
- `7841` Play Off inför direktkval till SHL — Direct qualification to SHL
- **`7157` HockeyAllsvenskan** — Regular season ← regular season
- `7840` Final "HockeyAllsvensk Mästare" — Final
- **`7842` Slutspel inför Direktkval till SHL** — Direct qualification to SHL ← playoffs

### 2015/16

- `6700` Direktkval till SHL — Direct qualification to SHL
- `7086` Play Off inför direktkval till SHL — Direct qualification to SHL
- **`6053` HockeyAllsvenskan** — Regular season ← regular season
- `6702` HockeyAllsvenska finalen — Final
- **`6701` Slutspelsserien** — Playoffs ← playoffs
- `6703` Kval till HockeyAllsvenskan — Qualification

### 2014/15

- `5984` HockeyAllsvenska finalen — Final
- `5963` Kval till HockeyAllsvenskan — Qualification
- **`5964` Slutspelsserien** — Playoffs ← playoffs
- `6003` Direktkval till SHL — Direct qualification to SHL
- **`5057` HockeyAllsvenskan** — Regular season ← regular season

### 2013/14

- `4915` Kval till HockeyAllsvenskan — Qualification
- **`4901` PlayOff-serien** — Playoffs ← playoffs
- **`3906` HockeyAllsvenskan** — Regular season ← regular season

### 2012/13

- `3805` Kval till HockeyAllsvenskan — Qualification
- **`3804` PlayOff-serien** — Playoffs ← playoffs
- **`3005` HockeyAllsvenskan** — Regular season ← regular season

### 2011/12

- `1837` Förkval till Kvalserien — Qualification
- `1869` Kval till HockeyAllsvenskan — Qualification
- **`966` HockeyAllsvenskan** — Regular season ← regular season

### 2010/11

- **`259` HockeyAllsvenskan** — Regular season ← regular season
- `833` Förkval till Kvalserien — Qualification
- `858` Kval till HockeyAllsvenskan — Qualification

### 2009/10

- **`9301` HockeyAllsvenskan** — Regular season ← regular season
- **`9299` Playoff till Kvalserien** — Playoffs ← playoffs
- `9302` Kval till HockeyAllsvenskan — Qualification

### 2008/09

- **`9305` HockeyAllsvenskan** — Regular season ← regular season
- **`9308` Playoff till Kvalserien** — Playoffs ← playoffs
- `9307` Kval till HockeyAllsvenskan — Qualification

### 2007/08

- **`9826` HockeyAllsvenskan** — Regular season ← regular season
- **`9861` Playoff till Kvalserien** — Playoffs ← playoffs
- `9859` Kval till HockeyAllsvenskan — Qualification

### 2006/07

- **`9830` HockeyAllsvenskan** — Regular season ← regular season
- **`9864` Playoff till Kvalserien** — Playoffs ← playoffs
- `9862` Kval till HockeyAllsvenskan — Qualification

### 2005/06

- **`9834` HockeyAllsvenskan** — Regular season ← regular season
- `9865` Kval till HockeyAllsvenskan — Qualification

### 2004/05 (not read: before HockeyAllsvenskan existed under that name)

- `9867` Allsvenskan Norra — Regular season
- `9871` Allsvenskan Norra Forts. — Regular season
- `9869` Allsvenskan Södra — Regular season
- `9870` Allsvenskan Södra Forts. — Regular season
- `9873` Kvalserien Norra till Allsv. — Qualification
- `9874` Playoff till Kvalserien — Playoffs
- `9872` SuperAllsvenskan — Regular season
