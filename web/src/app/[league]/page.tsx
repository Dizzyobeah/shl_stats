import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LOADING, Notice, Skeleton } from "@/components/bits";
import { StatTable } from "@/components/StatTable";
import { LiveRefresh } from "@/components/LiveRefresh";
import { standings, today } from "@/lib/data";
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
          <Suspense><Today league={key} /></Suspense>
          {data.sections.map((sec) => <Block key={sec.title} sec={sec} />)}
        </>
      ) : <Notice>{LOADING}</Notice>}
    </>
  );
}

const HEADING = { today: "Games today", upcoming: "Next games", latest: "Latest games" } as const;

// The day's games under the caption: start time, clubs with their logos, the score while it is on and when it is over.
async function Today({ league }: { league: string }) {
  const data = await today(league);
  if (!data) return null;
  return (
    <section>
      {data.kind === "over" ? (
        <><h2>Season over</h2><p className="caption">{data.winner ? `${data.winner} won ${data.decided === "playoffs" ? "the title" : "the regular season"}.` : "The season is over."}</p></>
      ) : (
        <>
          <h2>{HEADING[data.kind]}, {data.date}</h2>
          {data.table && <StatTable table={data.table} />}
        </>
      )}
      {data.live && <LiveRefresh />}
    </section>
  );
}

function Block({ sec }: { sec: Section }) {
  return (
    <section>
      <h2>{sec.title}</h2>
      {sec.table && <StatTable table={sec.table} />}
      {sec.rounds?.map((r) => (
        <div key={r.name}>
          <h3>{r.name}</h3>
          <StatTable table={{ columns: ["Tie", "Home", "Away", "Result"], rows: r.ties.map((t) => [t.tie, t.home, t.away, t.score]) }} />
        </div>
      ))}
    </section>
  );
}
