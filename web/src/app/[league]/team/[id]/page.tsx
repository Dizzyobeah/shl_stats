import { notFound } from "next/navigation";
import { Fragment, Suspense } from "react";
import { Skeleton } from "@/components/bits";
import { StatTable } from "@/components/StatTable";
import { team } from "@/lib/data";
import { league } from "@/lib/menu";
import type { Roster } from "@/lib/types";

// A club: its facts and links (when its league site has a page for it), titles, totals per season and every season's players.
// ?season= (the team links in the leader and player tables) puts that season's players first.
export default function Page(props: PageProps<"/[league]/team/[id]">) {
  return <Suspense fallback={<Skeleton />}><Team {...props} /></Suspense>;
}

function Players({ roster }: { roster: Roster }) {
  return (
    <>
      {roster.skaters && <><h3>Skaters</h3><StatTable table={roster.skaters} /></>}
      {roster.goalies && <><h3>Goalies</h3><StatTable table={roster.goalies} /></>}
    </>
  );
}

async function Team({ params, searchParams }: PageProps<"/[league]/team/[id]">) {
  const { league: key, id } = await params;
  if (!league(key)) notFound();
  const picked = (await searchParams).season;
  const data = await team(key, decodeURIComponent(id));
  if (!data) notFound();
  const first = data.rosters.find((r) => r.season === picked);
  const active = data.rosters.find((r) => r.season === data.active_season);
  return (
    <>
      <h1>{data.name}</h1>
      <p className="caption">SM champions {data.titles.length}x{data.titles.length ? `: ${data.titles.join(", ")}` : ""}</p>
      {data.club && (
        <>
          <dl className="facts">{data.club.facts.map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>)}</dl>
          <p className="links">{data.club.links.map((l) => <a key={l.href} href={l.href}>{l.text}</a>)}</p>
        </>
      )}
      {first && <><h2>Players, {first.season}</h2><Players roster={first} /></>}
      <h2>Seasons</h2>
      <StatTable table={data.stats} />
      {active && active !== first && <><h2>Current players, {active.season}</h2><Players roster={active} /></>}
      <h2>Players per season</h2>
      {data.rosters.map((r) => (
        <details key={r.season}>
          <summary>{r.season}</summary>
          <Players roster={r} />
        </details>
      ))}
    </>
  );
}
