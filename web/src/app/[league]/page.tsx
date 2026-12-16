import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LOADING, Notice, Skeleton } from "@/components/bits";
import { StatTable } from "@/components/StatTable";
import { standings } from "@/lib/data";
import { league } from "@/lib/menu";

// A league's home: the standings of its current season (both groups of a two-group league), as on the league's own page.
export default function Page(props: PageProps<"/[league]">) {
  return <Suspense fallback={<Skeleton />}><Home {...props} /></Suspense>;
}

async function Home({ params }: PageProps<"/[league]">) {
  const key = (await params).league;
  const lg = league(key);
  if (!lg) notFound();
  const data = await standings(key);
  if (!data) notFound();
  return (
    <>
      <h1>{lg.label} standings{data.season && `, ${data.season}`}</h1>
      {data.standings ? (
        <>
          <p className="caption">Updated daily. <a href={data.source} rel="noreferrer">The league&apos;s own table</a></p>
          <StatTable table={data.standings} />
        </>
      ) : <Notice>{LOADING}</Notice>}
    </>
  );
}
