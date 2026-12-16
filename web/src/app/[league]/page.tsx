import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LOADING, Notice, Skeleton } from "@/components/bits";
import { StatTable } from "@/components/StatTable";
import { standings } from "@/lib/data";
import { league } from "@/lib/menu";
import type { Section } from "@/lib/types";

// A league's home, laid out as the league's own page: the playoff and play-out trees (latest round first), then a table per group.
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
      {data.sections.length ? (
        <>
          <p className="caption">Updated daily. <a href={data.source} rel="noreferrer">The league&apos;s own page</a></p>
          {data.sections.map((sec) => <Block key={sec.title} sec={sec} />)}
        </>
      ) : <Notice>{LOADING}</Notice>}
    </>
  );
}

function Block({ sec }: { sec: Section }) {
  return (
    <section>
      <h2>{sec.title}</h2>
      {sec.table && <StatTable table={sec.table} left />}
      {sec.rounds?.map((r) => (
        <div key={r.name}>
          <h3>{r.name}</h3>
          <StatTable table={{ columns: ["Tie", "Home", "Away", "Result"], rows: r.ties.map((t) => [t.tie, t.home, t.away, t.score]) }} />
        </div>
      ))}
    </section>
  );
}
