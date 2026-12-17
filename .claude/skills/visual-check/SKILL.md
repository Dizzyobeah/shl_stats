---
name: visual-check
description: Check the hockey stats web app in a real browser, not just its tests. Use this whenever a change touches what a page looks like or how it lays out, even if the user only says "check it", "does it look right", "make sure the tables fit", "a column is cut off", "it looks wrong on my phone" or "show me a screenshot". Covers starting the API and the Next.js app locally, screenshots at a given width, and the table audit that finds cut-off values at every width. Use it before saying any layout or table change works.
---

# Visual check of the web app

Tests (pytest, Vitest) do not see the page. A table can pass every test and still cut a value in a 72px column. So for any layout change, start the app and look at it, then run the audit.

## 1. Start the two servers

Run from the repo root. Keep the pids so you can stop exactly these processes later.

```bash
export DATABASE_URL=postgresql://postgres:pw@localhost:55432/hockey   # the hockey-pg container (see local-data)
S=$(mktemp -d)                                                         # or any scratch folder
.venv/bin/python -m uvicorn api:app --port 8011 > $S/uv.log 2>&1 & echo $! > $S/uv.pid
rm -rf web/.next/cache                                                 # Next's 'use cache' keeps old data otherwise
cd web && npm run build >/dev/null && (API_URL=http://localhost:8011 npx next start -p 3011 > $S/nx.log 2>&1 & echo $! > $S/nx.pid); cd ..
sleep 8 && curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3011/shl   # expect 200
```

Rules that cost time before:
- **Rebuild and restart `next start` after every web change.** A production server does not pick up edits. `rm -rf web/.next/cache` after any database change, or the page shows stale rows.
- **A page that says "No games recorded yet" is missing local data, not a bug.** Load the league with the `local-data` skill, then restart Next as above.
- **Paths:** the landing page is `/<league>`, players `/<league>/players`, goalies `/<league>/goalies`, stage variants `?stage=playoffs`, current season `?current=1`. The league keys are in `web/src/generated/menu.json`.

## 2. Audit every table (the check that catches cut values)

```bash
node .claude/skills/visual-check/scripts/audit_tables.mjs                      # every page, five widths
node .claude/skills/visual-check/scripts/audit_tables.mjs --pages /shl/players --views 390x700
```

It loads each page at 1920, 1280, 1024, 768 and 390 pixels and reports:
- **cut cells**: a cell whose content is wider than its box. This must be 0. The script exits 1 when it is not, and prints the first ones.
- **tables wider than their box**: they scroll sideways, which is expected on a phone or a narrow tablet, and the name column stays in view.
- **pages wider than the screen**: must be 0 on phones.

Run it on the full set after any change to `web/src/components/StatTable.tsx` or the table CSS in `web/src/app/globals.css`. Full runs take several minutes (about 540 page views), so start with `--pages` on the page you changed, then run everything once before you finish.

## 3. Take a screenshot to look at

Headless Chrome needs the sandbox off in this environment, so run these with the sandbox disabled. Save into a scratch folder, never into the repo.

```bash
cat > $S/shot.mjs <<'EOF2'
import { createRequire } from "node:module";
const { chromium } = createRequire(process.cwd() + "/web/package.json")("playwright");
const [url, width, height, out] = process.argv.slice(2);
const browser = await chromium.launch({ args: ["--no-sandbox"] });
const page = await browser.newPage({ viewport: { width: +width, height: +height }, isMobile: +width < 500, hasTouch: +width < 500 });
await page.goto(url, { waitUntil: "load" });
await page.waitForTimeout(600);
await page.screenshot({ path: out });
await browser.close();
EOF2
node $S/shot.mjs http://localhost:3011/sdhl/players 1280 900 $S/sdhl_1280.png
```

Then open the PNG with the Read tool and look at it. Check the things an audit cannot see: a name in the wrong place, a header that is not legible, a row that wraps oddly.

## 4. Stop the servers

Stop only the two processes you started, by pid:

```bash
kill $(cat $S/uv.pid) $(cat $S/nx.pid) 2>/dev/null; pkill -P $(cat $S/nx.pid) 2>/dev/null
```

## Reporting

Say what was checked: the pages, the widths, and the audit result (for example "0 cut cells in 540 page views"). If you did not run a page or a width, name it. A layout claim without the audit or a screenshot is not verified.

## Table rules to check against

`web/src/components/StatTable.tsx` and CLAUDE.md describe them: numbers and times stay on one line in a column as wide as their header and longest value (never under 72px, so Norra and Södra line up); text wraps; a row is at least 40px and grows for a wrapped club list; a table fills its box and scrolls sideways only when it is wider; the name column sticks.
