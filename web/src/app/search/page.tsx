import Link from "next/link";
import { Suspense } from "react";
import { Notice } from "@/components/bits";
import { search } from "@/lib/data";

export const metadata = { title: "Search" };

// Players, clubs and seasons of every league by any words of their name, ignoring case and accents. A plain GET form: ?q=.
export default function Page(props: PageProps<"/search">) {
  return (
    <>
      <h1>Search</h1>
      <Suspense fallback={<SearchForm q="" />}><Results {...props} /></Suspense>
    </>
  );
}

function SearchForm({ q }: { q: string }) {
  return (
    <form action="/search" className="pills" role="search">
      <input type="search" name="q" defaultValue={q} placeholder="Player, team or season, e.g. Lindberg, SAIK or 2019/2020" aria-label="Search" autoFocus />
      <button type="submit" className="pill on">Search</button>
    </form>
  );
}

async function Results({ searchParams }: PageProps<"/search">) {
  const raw = (await searchParams).q, q = typeof raw === "string" ? raw.trim() : "";
  const hits = q ? await search(q) : null;
  const groups = hits ? ([["Players", hits.players], ["Teams", hits.teams], ["Seasons", hits.seasons]] as const).filter(([, h]) => h.length) : [];
  return (
    <>
      <SearchForm q={q} />
      {hits && !groups.length && <Notice>Nothing found.</Notice>}
      {groups.map(([title, items]) => (
        <section key={title}>
          <h3>{title}</h3>
          <ul className="hits">{items.map((h) => <li key={h.url}><Link href={h.url}>{h.label}</Link></li>)}</ul>
        </section>
      ))}
    </>
  );
}
