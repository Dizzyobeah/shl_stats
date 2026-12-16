import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LOADING, Notice, Pills, Skeleton, TitleBars } from "@/components/bits";
import { titles } from "@/lib/data";
import { league } from "@/lib/menu";

const KIND = { champions: "SM champions", winners: "Regular-season winners" } as Record<string, string>;

export const metadata = { title: "League titles" };

// SM champions (SHL, SDHL) or regular-season winners (every league), ?kind=champions|winners.
export default function Page(props: PageProps<"/[league]/titles">) {
  return (
    <>
      <h1>League titles</h1>
      <Suspense fallback={<Skeleton />}><Titles {...props} /></Suspense>
    </>
  );
}

async function Titles({ params, searchParams }: PageProps<"/[league]/titles">) {
  const key = (await params).league, lg = league(key);
  if (!lg) notFound();
  const kind = (await searchParams).kind;
  const data = await titles(key, typeof kind === "string" ? kind : undefined);
  if (!data) notFound();
  if (!data.ready) return <Notice>{LOADING}</Notice>;
  return (
    <>
      {data.kinds.length > 1 && (
        <Pills label="Count" current={data.kind} items={data.kinds.map((k) => ({ key: k, label: KIND[k], href: `/${key}/titles?kind=${k}` }))} />
      )}
      <p className="caption">{data.caption}</p>
      {data.rows.length ? <TitleBars rows={data.rows} /> : <Notice>No titles recorded yet.</Notice>}
    </>
  );
}
