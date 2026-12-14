# Club pages (both leagues)

Each club has its own page on the league site. Its standings table links to it with **"Till lagsidan"** ("to the club page"): click a team name in the table and a popup shows that link. Its URL is `https://www.shl.se/team/<team uuid>/<owner instance id>/overview` (SDHL: `https://www.sdhl.se/team/...`). The uuid is the same as `info.team.uuid` in the player and standings rows; the owner instance id (`saik1_saik` for Skellefteå AIK) comes from the club endpoint below. The table itself is rendered by the page, not in its HTML: a plain fetch of the standings page shows no links, so read the club links from the rendered page, or build the URL from the uuid and the club endpoint.

## Endpoints the club page calls

Base: `https://www.shl.se/api/` or `https://www.sdhl.se/api/`. These take no `provider` parameter and answer for both leagues.

| Endpoint | What it returns | Verified |
|---|---|---|
| `sports-v2/teams/<team uuid>` | Object: `names` (`code`, `short`, `long`, `full`), `info` (`founded`, `golds` = SM gold text, `finals` = final appearances text, `address`, `phone`, `fax`, `email`, `chairman`, `manager`, `accreditation` = press contact, `facebook`, `instagram`, `twitter`), `contact` (social links), `uuid`, `nationality`, `arenaName` (often empty), `publicUrl` (the club's own website), `icon` (logo SVG), `ownerInstanceId` (used in the page URL), `siteDisplayName` | Skellefteå AIK on both sites |
| `sports-v2/athletes/by-team-uuid/<team uuid>` | The squad (current season) | shl.se squad tab |
| `sports-v2/staffs?page=0&pageSize=1000&teamUuid=<team uuid>` | Coaches and staff | shl.se squad tab |
| `sports-v2/upcoming-games/<team uuid>?gamePlace=` and `sports-v2/played-games/<team uuid>` | The club's schedule and results | shl.se schedule tab |
| `statistics-v2/team-page/overview-team-stats?teamUuid=<uuid>` | Team totals on the current season only (see the gotcha below) | shl.se, sdhl.se |
| `statistics-v2/team-page/stats-header?teamUuid=<uuid>` | Per-game figures (`GPG`, `GAPG`, `PPPerc`, `PKPerc`), current season | shl.se, sdhl.se |
| `statistics-v2/team-page/single-game-form?teamUuid=<uuid>` | Recent results | shl.se |
| `statistics-v2/league-standings?ssgtUuid=&teamUuid=<uuid>` | The club's standing rows | shl.se |

The listing endpoints `sports-v2/teams` and `sports-v2/all-teams` (without a uuid) return HTTP 404. Only the per-club form above works.

## Per-season team totals

The team page's own endpoints ignore the season: `overview-team-stats` and `stats-header` answer for the current season whatever `ssgtUuid`, `seasonUuid`, `season` or `ssgt` you pass (checked: a 2019/20 uuid returned the 2026/27 numbers). For a season, use the six team tables of `stats-info/` with `ssgtUuid=<season>&provider=<statnet|impleo>&count=50`: `teams_result`, `teams_shotsForward`, `teams_shotsAgainst`, `teams_powerplay`, `teams_penaltyKilling`, `teams_faceoff`. Each row has `info.uuid`, so merge the six tables by uuid. The app does this in `LeagueSite.team_seasons`.

## What the app stores

- `team_info` (`models.ClubInfo`): the `sports-v2/teams` fields the club page shows. The press contact (`accreditation`) and social links are not stored. Refreshed on every daily run (`Importer.import_clubs`).
- `team_stat` (`models.TeamSeason`): the per-season tables above.
- The team page (`/team`) shows the facts with a "Till lagsidan" link to the official page, and the club website as a second link.

## Gotchas

- The `golds` and `finals` texts are free text (e.g. `"3 st (1978, 2013, 2014)"`); show them as they are.
- `arenaName` is often empty; `info` fields are often missing for old or small clubs. Treat every field as optional.
- Clubs that exist only on stats.swehockey.se have no uuid, so they have no club page (see `swehockey.md`).
