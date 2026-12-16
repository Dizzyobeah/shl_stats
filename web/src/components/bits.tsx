// Small server components shared by the pages: the titles bar list, the series tree, pill links and notices.
import Link from "next/link";
import type { SeriesSeason, TitleRow } from "@/lib/types";

export const LOADING = "Loading the data for the first time, this takes a few minutes. Reload the page then.";

export function Notice({ children }: { children: React.ReactNode }) {
  return <p className="notice">{children}</p>;
}

export function Skeleton() {
  return <div className="skeleton" aria-busy="true" />;
}

// Team-coloured bars sized against the leader, the logo at the tip and the count after it (the same look as the race).
export function TitleBars({ rows }: { rows: TitleRow[] }) {
  const top = rows[0]?.titles || 1;
  return (
    <div className="bars">
      {rows.map((t) => (
        <div className="r" key={t.team_id} title={t.seasons.join(", ")}>
          <span className="n">{t.name}</span>
          <div className="t">
            <b style={{ width: `${(t.titles / top) * 100}%`, background: t.colour }} />
            {t.logo ? <img src={t.logo} alt="" /> : <i style={{ background: t.colour }} />}
            <em>{t.titles}</em>
          </div>
        </div>
      ))}
    </div>
  );
}

// A Swehockey-only league's menu: each season (newest first, the first open) with its series, linked to stats.swehockey.se.
export function SeriesTree({ tree }: { tree: SeriesSeason[] }) {
  return (
    <div className="tree">
      {tree.map((s, i) => (
        <details key={s.season} open={i === 0}>
          <summary>{s.season} ({s.series.length} series)</summary>
          <ul>
            {s.series.map((r) => (
              <li key={r.url}>
                <a href={r.url} target="_blank" rel="noopener">{r.name}</a> <span className="kind">{r.kind}</span>
                {r.read && <> <span className="read">read as {r.read}</span></>}
              </li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}

// A row of pill links, one per choice; the chosen one is highlighted.
export function Pills({ items, current, label }: { items: { key: string; label: string; href: string }[]; current: string; label: string }) {
  return (
    <nav className="pills" aria-label={label}>
      {items.map((i) => (
        <Link key={i.key} href={i.href} className="pill" aria-current={i.key === current ? "page" : undefined}>{i.label}</Link>
      ))}
    </nav>
  );
}
