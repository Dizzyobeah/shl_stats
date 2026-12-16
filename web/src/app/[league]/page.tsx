import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LOADING, Notice, Skeleton } from "@/components/bits";
import { RaceChart } from "@/components/RaceChart";
import { race } from "@/lib/data";
import { league } from "@/lib/menu";

// A league's home: the seasons race (cumulative seasons per team).
export default function Page(props: PageProps<"/[league]">) {
  return <Suspense fallback={<Skeleton />}><Race {...props} /></Suspense>;
}

async function Race({ params }: PageProps<"/[league]">) {
  const key = (await params).league;
  if (!league(key)) notFound();
  const data = await race(key);
  if (!data) notFound();
  return (
    <>
      <h1>Seasons in {data.title}</h1>
      {data.ready && data.seasons.length ? <><p className="caption">Updated daily.</p><RaceChart data={data} /></> : <Notice>{LOADING}</Notice>}
    </>
  );
}
