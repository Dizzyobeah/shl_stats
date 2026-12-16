import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeriesTree, Skeleton } from "@/components/bits";
import { series } from "@/lib/data";
import { league } from "@/lib/menu";

export const metadata = { title: "Series menu" };

// The menu tree of a Swehockey-only league: every season's series, and which the app reads as the regular season and the playoffs.
export default function Page(props: PageProps<"/[league]/series">) {
  return <Suspense fallback={<Skeleton />}><Series {...props} /></Suspense>;
}

async function Series({ params }: PageProps<"/[league]/series">) {
  const key = (await params).league;
  if (!league(key)?.series_menu) notFound();
  const data = await series(key);
  if (!data) notFound();
  return (
    <>
      <h1>{data.title}</h1>
      <p className="caption">The menu of series on stats.swehockey.se for each season. &apos;Read as&apos; marks the series the app shows as the regular season and the playoffs.</p>
      <SeriesTree tree={data.tree} />
    </>
  );
}
