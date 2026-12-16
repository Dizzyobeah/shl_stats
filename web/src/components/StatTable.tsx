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

// A club's logo before its name (a dot in its colour when it has no logo, as in the race).
function Name({ link }: { link: CellLink }) {
  if (link.logo === undefined) return <>{link.text}</>;
  return <span className="team">{link.logo ? <img src={link.logo} alt="" loading="lazy" /> : <i style={{ background: link.colour }} />}{link.text}</span>;
}

function Anchor({ link }: { link: CellLink }) {
  if (!link.href) return <Name link={link} />;
  return link.href.startsWith("/") ? <Link href={link.href}><Name link={link} /></Link> : <a href={link.href}><Name link={link} /></a>;
}

function Value({ cell, column }: { cell: Cell; column: string }) {
  if (column === "Foto") return cell ? <img src={String(cell)} alt="" loading="lazy" /> : null;
  if (Array.isArray(cell)) return <>{cell.map((l, i) => <span key={i}>{i > 0 && ", "}<Anchor link={l} /></span>)}</>;
  if (isLink(cell)) return <Anchor link={cell} />;
  return <>{cell === null ? "" : String(cell)}</>;
}

// The classes of a cell: the name column sticks on a phone; numbers are right-aligned unless the table is `left` (the standings).
export const cellClass = (i: number, stick: number, numeric: boolean, left = false) =>
  [i === stick && "stick", numeric && !left && "n"].filter(Boolean).join(" ") || undefined;

// A `left` table (the standings) has fixed column widths, so the tables of one page (Norra, Södra) line up column for column: every column the
// same width except the name column, which takes the rest (a phone scrolls sideways past the table's minimum width).
export const NUM_WIDTH = 72, NAME_MIN = 220;
export const columnWidths = (columns: number, stick: number): (number | null)[] => Array.from({ length: columns }, (_, i) => (i === stick ? null : NUM_WIDTH));

export function StatTable({ table, left = false }: { table: Table; left?: boolean }) {
  const [sort, setSort] = useState<{ col: number; desc: boolean } | null>(null);
  const rows = useMemo(() => (sort ? sortRows(table.rows, sort.col, sort.desc) : table.rows), [table.rows, sort]);
  const click = (col: number) => setSort((s) => ({ col, desc: s?.col === col ? !s.desc : true }));
  if (!table.rows.length) return null;
  // the name column (the first that links a player or team; old players have no link) stays in view while a phone scrolls sideways
  const stick = table.columns.findIndex((_, i) => table.rows.some((r) => isLink(r[i])));
  const cls = (i: number, n = false) => cellClass(i, stick, n, left);
  return (
    <div className={left ? "table fixed" : "table"}>
      <table style={left ? { minWidth: NAME_MIN + NUM_WIDTH * (table.columns.length - 1) } : undefined}>
        {left && <colgroup>{columnWidths(table.columns.length, stick).map((w, i) => <col key={i} style={w ? { width: w } : undefined} />)}</colgroup>}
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
