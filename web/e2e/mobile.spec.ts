import { expect, test } from "@playwright/test";

// The app fits the screen it is on, works by touch on a phone, and installs as an app that copes without a connection.
const PAGES = ["/shl", "/shl/titles", "/shl/players", "/shl/games", "/shl/team/FBK", "/shl/season/2024-2025", "/hockeyallsvenskan/series", "/search?q=lindberg"];

test.describe("on a phone", () => {
  test.use({ viewport: { width: 360, height: 740 }, isMobile: true, hasTouch: true });

  for (const path of PAGES) {
    test(`${path} never scrolls sideways`, async ({ page }) => {
      await page.goto(path);
      await expect(page.locator(".skeleton")).toHaveCount(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
    });
  }

  test("the theme button and the current league stay in view", async ({ page }) => {
    await page.goto("/u19_sodra/titles");
    await expect(page.getByRole("button", { name: "Colour theme" })).toBeInViewport();
    await expect(page.locator("header nav[aria-label=League] [aria-current=page]")).toBeInViewport({ ratio: 1 });
    await expect(page.locator("header nav[aria-label=Section] [aria-current=page]")).toBeInViewport({ ratio: 1 });
  });

  test("a wide table keeps the player's name in view while it scrolls", async ({ page }) => {
    await page.goto("/shl/players");
    const table = page.locator(".table").first();
    await table.evaluate((t) => (t.scrollLeft = 400));
    await expect(page.locator(".table tbody tr").first().locator("td.stick")).toBeInViewport();
  });

  test("form fields are 16px so iOS does not zoom in", async ({ page }) => {
    await page.goto("/search");
    expect(await page.locator("input[type=search]").evaluate((e) => getComputedStyle(e).fontSize)).toBe("16px");
  });
});

for (const [w, h] of [[360, 740], [740, 360], [1920, 1080], [2560, 1440]]) {
  test(`the race fills a ${w}x${h} screen without scrolling`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto("/shl/race");
    const box = page.locator(".race-box");
    await expect(page.locator(".race-box svg rect").first()).toBeVisible();
    const r = (await box.boundingBox())!;
    expect(r.width).toBeGreaterThan(Math.min(w, 1920) - 80); // the full width (up to 1920px)
    if (h >= 500) { // a phone on its side scrolls: the chart keeps a usable minimum height
      expect(r.y + r.height).toBeLessThanOrEqual(h);
      expect(r.y + r.height).toBeGreaterThan(h - 60);
    }
    const svg = (await page.locator(".race-box svg").boundingBox())!;
    expect(Math.abs(svg.height - r.height)).toBeLessThan(2); // the drawing follows its box
  });
}

test("installable: manifest, icons, service worker, Apple tags", async ({ page, request }) => {
  await page.goto("/shl");
  const href = await page.locator("link[rel=manifest]").getAttribute("href");
  const m = await (await request.get(href!)).json();
  expect(m).toMatchObject({ display: "standalone", start_url: "/", id: "/" });
  for (const purpose of ["any", "maskable"]) expect(m.icons.some((i: { purpose: string; sizes: string }) => i.purpose === purpose && i.sizes === "512x512")).toBe(true);
  for (const i of m.icons) expect((await request.get(i.src)).ok()).toBe(true);
  await expect(page.locator("link[rel=apple-touch-icon]")).toHaveCount(1);
  await expect(page.locator("meta[name=viewport]")).toHaveAttribute("content", /viewport-fit=cover/);
  expect(await page.evaluate(async () => !!(await navigator.serviceWorker.ready).active)).toBe(true);
});

test("without a connection: a banner, and the offline page for a new load", async ({ page, context }) => {
  await page.goto("/shl");
  await page.evaluate(async () => { await navigator.serviceWorker.ready; });
  await page.reload(); // now controlled by the worker
  await context.setOffline(true);
  await expect(page.getByRole("status")).toHaveText(/Offline/);
  await page.goto("/shl/titles").catch(() => {});
  await expect(page.getByRole("heading", { name: "No connection" })).toBeVisible();
  await context.setOffline(false);
});
