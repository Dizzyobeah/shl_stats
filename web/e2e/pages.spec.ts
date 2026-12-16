import { expect, test, type Page } from "@playwright/test";

// Every page type for a site league, the women's league and a Swehockey-only league, with no console errors.
const PAGES = [
  "/shl", "/shl/titles", "/shl/titles?kind=winners", "/shl/players", "/shl/goalies?current=1", "/shl/games", "/shl/team/FBK?season=2024%2F2025",
  "/shl/season/2024-2025", "/sdhl", "/sdhl/players?stage=playoffs", "/hockeyallsvenskan", "/hockeyallsvenskan/series",
  "/hockeyallsvenskan/players?stage=qualification", "/hockeyallsvenskan/team/swe%3AIF%20Troja%2FLjungby", "/search?q=lindberg",
];

function watch(page: Page) {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

for (const path of PAGES) {
  test(`renders ${path}`, async ({ page }) => {
    const errors = watch(page);
    const res = await page.goto(path);
    expect(res?.status()).toBe(200);
    await expect(page.locator("h1").first()).toBeVisible();
    await expect(page.locator(".skeleton")).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}

test("the menus are links: league switch keeps the section, back works", async ({ page }) => {
  await page.goto("/shl/players");
  // the shell's nav (no section known yet) is replaced by the live one; a click before that goes to the league's home
  await expect(page.locator("a", { hasText: /^SDHL$/ })).toHaveCount(1);
  await page.getByRole("link", { name: "SDHL", exact: true }).click();
  await expect(page).toHaveURL(/\/sdhl\/players$/);
  await page.getByRole("link", { name: "League titles" }).click();
  await expect(page).toHaveURL(/\/sdhl\/titles$/);
  await page.goBack();
  await expect(page).toHaveURL(/\/sdhl\/players$/);
});

test("a header click sorts the table, a player link opens the player", async ({ page }) => {
  await page.goto("/shl/players");
  const first = () => page.locator(".table tbody tr").first().innerText();
  const before = await first();
  const gp = page.getByRole("button", { name: "GP", exact: true });
  await expect(async () => { // a click before the table is hydrated does nothing
    await gp.click();
    await expect(page.locator("th[aria-sort]")).toHaveCount(1, { timeout: 500 });
  }).toPass();
  expect(await first()).not.toBe(before);
  await page.locator(".table a[href*='/player/']").first().click(); // players from before the site's ids have no page
  await expect(page).toHaveURL(/\/shl\/player\//);
  await expect(page.getByRole("heading", { name: "Seasons" })).toBeVisible();
});

test("team games: picking a team is a new URL", async ({ page }) => {
  await page.goto("/shl/games");
  await page.getByLabel("Team").selectOption({ index: 1 });
  await expect(page).toHaveURL(/team=/);
  await expect(page.locator(".table tbody tr").first()).toBeVisible();
});

test("the theme choice holds across full page loads", async ({ page }) => {
  await page.goto("/shl");
  const button = page.getByRole("button", { name: "Colour theme" });
  await expect(async () => { // system -> light -> dark; a click before hydration does nothing
    await button.click();
    await expect(button).toHaveAttribute("title", "Theme: Dark", { timeout: 300 });
  }).toPass();
  await page.goto("/shl/titles");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("the race draws bars and plays", async ({ page }) => {
  await page.goto("/shl/race");
  await expect(page.locator(".race svg rect").first()).toBeVisible();
  await page.waitForTimeout(1500);
  await expect(page.locator(".race svg rect")).not.toHaveCount(0);
});

test("old Streamlit links redirect", async ({ page }) => {
  await page.goto("/team?league=shl&id=FBK&season=2024%2F2025");
  await expect(page).toHaveURL(/\/shl\/team\/FBK\?season=2024%2F2025$/);
  await page.goto("/top_goalies");
  await expect(page).toHaveURL(/\/shl\/goalies$/);
});
