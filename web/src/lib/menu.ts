// The league menu (labels, stages, title kinds), generated from api.py: `.venv/bin/python api.py menu > web/src/generated/menu.json`.
// A copy, not a fetch, so the menus are part of the prerendered shell; tests/test_api.py checks it matches the API.
import data from "@/generated/menu.json";
import type { League } from "./types";

export const LEAGUES: League[] = data.leagues;

export const league = (key: string): League | undefined => LEAGUES.find((l) => l.key === key);

// Season names have a slash (2025/2026); in a route they use a dash (counts.season_link).
export const seasonName = (slug: string) => slug.replace("-", "/");
