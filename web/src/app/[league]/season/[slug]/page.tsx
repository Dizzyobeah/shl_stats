import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeriesTree, Skeleton } from "@/components/bits";
import { StatTable } from "@/components/StatTable";
import { season } from "@/lib/data";
import { league, seasonName } from "@/lib/menu";

// A season: the standings (clubs linked to their pages), the SM champion, and for a Swehockey-only league its series menu.
export default function Page(props: PageProps<"/[league]/season/[slug]">) {
  return <Suspense fallback={<Skeleton />}><Season {...props} /></Suspense>;
}

async function Season({ params }: PageProps<"/[league]/season/[slug]">) {
  const { league: key, slug } = await params;
  if (!league(key)) notFound();
  const data = await season(key, seasonName(slug));
  if (!data) notFound();
  return (
    <>
      <h1>Season {data.name}</h1>
      <p className="caption">{data.champion_line}</p>
      <StatTable table={data.standings} />
      {data.series && <><h2>Series of the season</h2><SeriesTree tree={data.series} /></>}
    </>
  );
}
