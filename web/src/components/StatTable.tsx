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

// One look for every table: fixed columns (the same width for the same kind of column in every league), every cell left-aligned, rows of
// one height. A name column takes the wide width; text columns (club lists, rounds) a bit less; the photo column is narrow; numbers are 72px.
export const WIDTH = { name: 220, text: 260, date: 120, photo: 52, number: 72 };
const NAME = ["Spelare", "Team"], DATE = ["Säsong", "Datum"], TEXT = ["LAG", "Lag", "Serie", "Match", "Tie", "Home", "Away", "Result", "Hemma", "Borta", "Motstånd", "Arena"];

export const columnWidths = (columns: string[]): number[] =>
  columns.map((c) => (NAME.includes(c) ? WIDTH.name : DATE.includes(c) ? WIDTH.date : TEXT.includes(c) ? WIDTH.text : c === "Foto" ? WIDTH.photo : WIDTH.number));

// The name column sticks on a phone: the name column, else the first link column.
export const stickColumn = (table: Table): number => {
  const name = table.columns.findIndex((c) => NAME.includes(c));
  return name >= 0 ? name : table.columns.findIndex((_, i) => table.rows.some((r) => isLink(r[i])));
};

// The text of a cell, for its tooltip: a long club list is cut to the column, the whole list is on hover.
export const plainText = (c: Cell): string =>
  c === null ? "" : Array.isArray(c) ? c.map((l) => l.text).join(", ") : isLink(c) ? c.text : String(c);

export function StatTable({ table }: { table: Table }) {
  const [sort, setSort] = useState<{ col: number; desc: boolean } | null>(null);
  const rows = useMemo(() => (sort ? sortRows(table.rows, sort.col, sort.desc) : table.rows), [table.rows, sort]);
  const click = (col: number) => setSort((s) => ({ col, desc: s?.col === col ? !s.desc : true }));
  if (!table.rows.length) return null;
  const stick = stickColumn(table);
  const widths = columnWidths(table.columns);
  const minWidth = widths.reduce((a, b) => a + b, 0);
  return (
    <div className="table fixed">
      <table style={{ width: minWidth }}>
        <colgroup>{widths.map((w, i) => <col key={i} style={{ width: w }} />)}</colgroup>
        <thead>
          <tr>
            {table.columns.map((h, i) => (
              <th key={h} className={i === stick ? "stick" : undefined} aria-sort={sort?.col === i ? (sort.desc ? "descending" : "ascending") : undefined}>
                <button type="button" onClick={() => click(i)}>{h}</button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r}>
              {row.map((cell, i) => (
                <td key={i} className={i === stick ? "stick" : undefined} title={plainText(cell)}>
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
