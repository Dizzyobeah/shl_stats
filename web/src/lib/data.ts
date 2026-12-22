// Every read the pages make, from the internal API (api.py). Each result is cached for a day ('days') and tagged with its league,
// so the importer's call to /api/revalidate after a league's refresh replaces it at once. Only the server runs this file.
import "server-only";
import { cacheLife, cacheTag } from "next/cache";
import type { Games, Leaders, Player, Race, Search, Season, Series, Standings, Team, Titles, Today } from "./types";

const API = process.env.API_URL ?? "http://localhost:8000";

async function get<T>(path: string, params: Record<string, string | undefined> = {}): Promise<T | null> {
  const query = new URLSearchParams(Object.entries(params).filter((e): e is [string, string] => e[1] !== undefined));
  const res = await fetch(`${API}${path}${query.size ? `?${query}` : ""}`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`API ${path}: HTTP ${res.status}`);
  return res.json();
}

const path = (...parts: string[]) => "/" + parts.map(encodeURIComponent).join("/");

export async function race(league: string) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Race>(path(league, "race"));
}

export async function standings(league: string) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Standings>(path(league, "standings"));
}

// Today's games change while they are on (the importer reads them every two minutes), so this is the one read that is not kept for a day.
export async function today(league: string) {
  "use cache";
  cacheLife({ stale: 30, revalidate: 60, expire: 300 });
  cacheTag(league);
  return get<Today>(path(league, "today"));
}

export async function titles(league: string, kind?: string) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Titles>(path(league, "titles"), { kind });
}

export async function leaders(league: string, kind: "players" | "goalies", stage: string, current: boolean) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Leaders>(path(league, "leaders"), { kind, stage, current: String(current) });
}

export async function player(league: string, id: string) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Player>(path(league, "players", id));
}

export async function team(league: string, id: string) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Team>(path(league, "teams", id));
}

export async function season(league: string, name: string) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Season>(path(league, "season"), { name });
}

export async function series(league: string) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Series>(path(league, "series"));
}

export async function games(league: string, season?: string, team?: string) {
  "use cache";
  cacheLife("days");
  cacheTag(league);
  return get<Games>(path(league, "games"), { season, team });
}

export async function search(q: string) {
  "use cache";
  cacheLife("hours");
  cacheTag("search");
  return (await get<Search>("/search", { q })) ?? { players: [], teams: [], seasons: [] };
}
