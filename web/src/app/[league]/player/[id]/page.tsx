import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Skeleton } from "@/components/bits";
import { StatTable } from "@/components/StatTable";
import { player } from "@/lib/data";
import { league } from "@/lib/menu";

// A player: portrait, bio, career totals per stage, season lines (clubs linked) and the game log per season (SHL, where shl.se has one).
export default function Page(props: PageProps<"/[league]/player/[id]">) {
  return <Suspense fallback={<Skeleton />}><Player {...props} /></Suspense>;
}

async function Player({ params }: PageProps<"/[league]/player/[id]">) {
  const { league: key, id } = await params;
  if (!league(key)) notFound();
  const data = await player(key, decodeURIComponent(id));
  if (!data) notFound();
  return (
    <>
      <div className="player-head">
        {data.photo && <img src={data.photo} alt="" />}
        <div>
          <h1>{data.name}</h1>
          {data.bio && <p className="caption">{data.bio}</p>}
        </div>
      </div>
      {data.careers.map((c) => (
        <section key={c.stage}>
          <h2>{c.label}</h2>
          <StatTable table={c.table} />
        </section>
      ))}
      <h2>Seasons</h2>
      <StatTable table={data.seasons} />
      {data.log.length > 0 && (
        <>
          <h2>Game log</h2>
          {data.log.map((l, i) => (
            <details key={l.season} open={i === 0}>
              <summary>{l.season}</summary>
              <StatTable table={l.table} />
            </details>
          ))}
        </>
      )}
    </>
  );
}
