import { defineConfig } from "@playwright/test";

// End-to-end checks against a running frontend (and its API over a loaded database): BASE_URL, default the local `next start`.
export default defineConfig({
  testDir: "e2e",
  use: { baseURL: process.env.BASE_URL ?? "http://localhost:3000" },
  projects: [{ name: "chromium", use: { browserName: "chromium" } }, { name: "phone", use: { browserName: "chromium", viewport: { width: 390, height: 844 } } }],
});
