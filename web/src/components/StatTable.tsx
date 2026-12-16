"use client";
// Every table of the app (views.table on the API side): click a header to sort (the first click sorts descending, the best first; then the
// direction alternates), numbers by value, text in Swedish order, empty cells last. A 'Foto' column holds portraits; link cells are links.
import Link from "next/link";
import { useMemo, useState } from "react";
import type { Cell, Link as CellLink, Table } from "@/lib/types";

const isLink = (c: Cell): c is CellLink => typeof c === "object" && c !== null && !Array.isArray(c);

export function sortKey(c: Cell): string | number | null {
  if (c === null || c === "") return null;
  if (Array.isArray(c)) return c.map((l) => l.text).join(", ");
  if (isLink(c)) return c.text;
  if (typeof c === "boolean") return c ? 1 : 0;
  return c;
}

export function sortRows(rows: Cell[][], col: number, desc: boolean): Cell[][] {
  return [...rows].sort((a, b) => {
    const x = sortKey(a[col]), y = sortKey(b[col]);
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1; // empty cells last, either direction
    const c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "sv");
    return desc ? -c : c;
  });
}

function Anchor({ link }: { link: CellLink }) {
  if (!link.href) return <>{link.text}</>;
  return link.href.startsWith("/") ? <Link href={link.href}>{link.text}</Link> : <a href={link.href}>{link.text}</a>;
}

function Value({ cell, column }: { cell: Cell; column: string }) {
  if (column === "Foto") return cell ? <img src={String(cell)} alt="" loading="lazy" /> : null;
  if (Array.isArray(cell)) return <>{cell.map((l, i) => <span key={i}>{i > 0 && ", "}<Anchor link={l} /></span>)}</>;
  if (isLink(cell)) return <Anchor link={cell} />;
  return <>{cell === null ? "" : String(cell)}</>;
}

export function StatTable({ table }: { table: Table }) {
  const [sort, setSort] = useState<{ col: number; desc: boolean } | null>(null);
  const rows = useMemo(() => (sort ? sortRows(table.rows, sort.col, sort.desc) : table.rows), [table.rows, sort]);
  const click = (col: number) => setSort((s) => ({ col, desc: s?.col === col ? !s.desc : true }));
  if (!table.rows.length) return null;
  // the name column (the first that links a player or team; old players have no link) stays in view while a phone scrolls sideways
  const stick = table.columns.findIndex((_, i) => table.rows.some((r) => isLink(r[i])));
  const cls = (i: number, n?: boolean) => [i === stick && "stick", n && "n"].filter(Boolean).join(" ") || undefined;
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            {table.columns.map((h, i) => (
              <th key={h} className={cls(i)} aria-sort={sort?.col === i ? (sort.desc ? "descending" : "ascending") : undefined}>
                <button type="button" onClick={() => click(i)}>{h}</button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r}>
              {row.map((cell, i) => (
                <td key={i} className={cls(i, typeof cell === "number")}>
                  <Value cell={cell} column={table.columns[i]} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
