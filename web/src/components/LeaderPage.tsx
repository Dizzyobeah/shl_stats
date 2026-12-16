// The top players and top goalies pages (one component, two routes): all time or the current season (?current=1), for one stage
// (?stage=, the stages the league has). At most 500 rows, sortable.
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LOADING, Notice, Pills, Skeleton } from "@/components/bits";
import { StatTable } from "@/components/StatTable";
import { leaders } from "@/lib/data";
import { league } from "@/lib/menu";

type Props = { kind: "players" | "goalies"; params: Promise<{ league: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> };

export function LeaderPage(props: Props) {
  return <Suspense fallback={<Skeleton />}><Leaders {...props} /></Suspense>;
}

async function Leaders({ kind, params, searchParams }: Props) {
  const key = (await params).league, lg = league(key);
  if (!lg) notFound();
  const sp = await searchParams;
  const stage = lg.stages.some((s) => s.key === sp.stage) ? String(sp.stage) : "regular";
  const current = sp.current === "1";
  const data = await leaders(key, kind, stage, current);
  if (!data) notFound();
  const href = (s: string, c: boolean) => `/${key}/${kind}?` + new URLSearchParams({ ...(s !== "regular" && { stage: s }), ...(c && { current: "1" }) });
  return (
    <>
      <h1>{data.title}</h1>
      <Pills label="Period" current={current ? "current" : "all"}
             items={[{ key: "all", label: "All time", href: href(stage, false) }, { key: "current", label: "Current season", href: href(stage, true) }]} />
      {lg.stages.length > 1 && (
        <Pills label="Stage" current={stage} items={lg.stages.map((s) => ({ key: s.key, label: s.label, href: href(s.key, current) }))} />
      )}
      {!data.ready ? <Notice>{LOADING}</Notice> : (
        <>
          <p className="caption">{data.caption}</p>
          {data.table.rows.length ? <StatTable table={data.table} /> : <Notice>No games recorded yet.</Notice>}
        </>
      )}
    </>
  );
}
