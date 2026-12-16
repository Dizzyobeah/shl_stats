"use client";
// The season and team menus of the team games page: a choice is a new URL (?season=&team=), so it can be shared and the back button works.
import { useRouter } from "next/navigation";
import type { Games } from "@/lib/types";

export function GamesPicker({ league, data }: { league: string; data: Games }) {
  const router = useRouter();
  const go = (season: string | null, team: string | null) =>
    router.push(`/${league}/games?${new URLSearchParams({ ...(season && { season }), ...(team && { team }) })}`);
  return (
    <div className="pills">
      <select aria-label="Season" value={data.season ?? ""} onChange={(e) => go(e.target.value, null)}>
        {data.seasons.map((s) => <option key={s} value={s}>{s}</option>)}
      </select>
      <select aria-label="Team" value={data.team ?? ""} onChange={(e) => go(data.season, e.target.value)}>
        {data.teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
      </select>
    </div>
  );
}
