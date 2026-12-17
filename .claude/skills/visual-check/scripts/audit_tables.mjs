// Audit every table in the running web app at several widths: a cell whose content is cut (it overflows its box),
// and the table's fit (filling the box, or wider and scrolling sideways). Exits 1 when any value is cut.
// Usage (from the repo root): node .claude/skills/visual-check/scripts/audit_tables.mjs [--base http://localhost:3011]
//   [--pages /shl,/sdhl/players] [--views 1920x1000,390x700] [--json out.json]
// Playwright comes from web/node_modules, so run `npm ci` in web/ first. Chrome runs with its sandbox off (needed here).
import { createRequire } from "node:module";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

const require = createRequire(path.resolve("web/package.json"));
const { chromium } = require("playwright");

const arg = (name, fallback) => {
  const i = process.argv.indexOf(name);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const base = arg("--base", "http://localhost:3011");
const views = arg("--views", "1920x1000,1280x800,1024x768,768x1024,390x700").split(",").map((v) => v.split("x").map(Number));
const jsonOut = arg("--json", null);

// Default pages: every league's landing, players, goalies (all time and current season), titles and each stage variant.
const menu = JSON.parse(readFileSync("web/src/generated/menu.json", "utf8")).leagues;
const defaultPages = menu.flatMap((lg) => [
  `/${lg.key}`, `/${lg.key}/players`, `/${lg.key}/goalies`, `/${lg.key}/players?current=1`,
  `/${lg.key}/goalies?current=1`, `/${lg.key}/titles`,
  ...lg.stages.slice(1).flatMap((st) => [`/${lg.key}/players?stage=${st.key}`, `/${lg.key}/goalies?stage=${st.key}`]),
]);
const pages = arg("--pages", null)?.split(",") ?? defaultPages;

const browser = await chromium.launch({ args: ["--no-sandbox"] });
const results = [];
let missing = 0;
for (const [w, h] of views) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, isMobile: w < 500, hasTouch: w < 500 });
  for (const url of pages) {
    const response = await page.goto(base + url, { waitUntil: "load" }).catch(() => null);
    if (!response || response.status() !== 200) { missing++; continue; }
    await page.waitForTimeout(250);
    const found = await page.evaluate(() => {
      const cut = [];
      for (const t of document.querySelectorAll(".table")) {
        for (const c of t.querySelectorAll("th, td")) {
          if (c.scrollWidth > c.clientWidth + 1) cut.push(c.textContent.trim().slice(0, 40));
        }
      }
      const tables = [...document.querySelectorAll(".table table")]
        .filter((t) => t.getBoundingClientRect().width > 0)
        .map((t) => ({ width: t.getBoundingClientRect().width, box: t.parentElement.getBoundingClientRect().width, minWidth: parseInt(t.style.minWidth || "0") }));
      return { cut, tables, pageWider: document.documentElement.scrollWidth > innerWidth };
    });
    results.push({ view: `${w}x${h}`, url, ...found });
  }
  await page.close();
}
await browser.close();

const cut = results.filter((r) => r.cut.length);
const scrolls = results.filter((r) => r.tables.some((t) => t.minWidth > t.box));
const wider = results.filter((r) => r.pageWider);
console.log(`checked ${results.length} page-views (${pages.length} pages x ${views.length} widths), ${missing} skipped (not 200)`);
console.log(`cut cells: ${cut.length} page-views`);
for (const r of cut.slice(0, 20)) console.log(`  ${r.view} ${r.url}: ${[...new Set(r.cut)].slice(0, 5).join(" | ")}`);
console.log(`tables wider than their box (scroll sideways): ${scrolls.length} page-views`);
console.log(`pages wider than the screen: ${wider.length} page-views`);
if (jsonOut) writeFileSync(jsonOut, JSON.stringify(results, null, 1));
process.exit(cut.length ? 1 : 0);
