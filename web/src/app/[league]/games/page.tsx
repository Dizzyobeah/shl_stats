import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LOADING, Notice, Skeleton } from "@/components/bits";
import { GamesPicker } from "@/components/GamesPicker";
import { StatTable } from "@/components/StatTable";
import { games } from "@/lib/data";
import { league } from "@/lib/menu";

export const metadata = { title: "Team games" };

// One team's games of a season, from its side (?season=&team=; by default the newest season and the first team by name).
export default function Page(props: PageProps<"/[league]/games">) {
  return (
    <>
      <h1>Team games</h1>
      <Suspense fallback={<Skeleton />}><Games {...props} /></Suspense>
    </>
  );
}

async function Games({ params, searchParams }: PageProps<"/[league]/games">) {
  const key = (await params).league;
  if (!league(key)) notFound();
  const sp = await searchParams;
  const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);
  const data = await games(key, one(sp.season), one(sp.team));
  if (!data) notFound();
  if (!data.ready) return <Notice>{LOADING}</Notice>;
  if (!data.seasons.length) return <Notice>No games stored yet.</Notice>;
  return (
    <>
      <GamesPicker league={key} data={data} />
      {data.table && (
        <>
          <p className="caption">{data.table.rows.length} games. H/B = home/away; OTW/OTL = decided in overtime, SOW/SOL on penalty shots.</p>
          <StatTable table={data.table} />
        </>
      )}
    </>
  );
}
