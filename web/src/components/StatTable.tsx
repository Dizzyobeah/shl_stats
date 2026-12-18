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

// The zone of a row's place in its league's table (the club cell carries it, views.SeasonView): the row's class draws a bar in that colour.
export function rowZone(row: Cell[]): string | undefined {
  const zone = row.find((c): c is CellLink => isLink(c) && c.zone !== undefined)?.zone;
  return zone && `zone-${zone}`;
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

// One look for every table: every cell left-aligned, rows at least 40px. Columns never cut a value: numbers, times and results stay on one
// line in a column wide enough for them and their header; text wraps (a club list, a home/away word) and a row grows to fit it. A table
// fills its box on a wide screen and scrolls sideways (the name column stays put) when it is narrower than its columns.
export const WIDTH = { name: 220, text: 260, date: 120, photo: 64, number: 72 };
const CHAR = 9, PAD = 16; // a 14px figure is about 9px; a cell has 8px padding each side
const NAME = ["Spelare", "Team"], DATE = ["Säsong", "Datum"], TEXT = ["LAG", "Lag", "Serie", "Match", "Tie", "H/B", "Home", "Away", "Result", "Hemma", "Borta", "Motstånd", "Arena"];

// The text a cell shows (a club list joined, a link's text).
const textOf = (c: Cell): string =>
  c === null ? "" : Array.isArray(c) ? c.map((l) => l.text).join(", ") : isLink(c) ? c.text : String(c);

// The width of each column: a name, text, date or photo column is fixed by its header; any other column is as wide as its header or its
// longest value needs (never less than a number column's 72px, so the same numbers line up in every table).
export const columnWidths = (table: Table): number[] =>
  table.columns.map((c, i) => {
    if (NAME.includes(c)) return WIDTH.name;
    if (DATE.includes(c)) return WIDTH.date;
    if (TEXT.includes(c)) return WIDTH.text;
    if (c === "Foto") return WIDTH.photo;
    const longest = Math.max(c.length, ...table.rows.map((r) => textOf(r[i]).length));
    return Math.max(WIDTH.number, Math.ceil(longest * CHAR + PAD));
  });

// The name column sticks on a phone: the name column, else the first link column.
export const stickColumn = (table: Table): number => {
  const name = table.columns.findIndex((c) => NAME.includes(c));
  return name >= 0 ? name : table.columns.findIndex((_, i) => table.rows.some((r) => isLink(r[i])));
};

// A value that stays on one line: a number, a time (2331:45), a score (3-0), a date.
export const isNumeric = (c: Cell): boolean =>
  typeof c === "number" || (typeof c === "string" && /^[\d\s.,:%+\-/]+$/.test(c));

export function StatTable({ table }: { table: Table }) {
  const [sort, setSort] = useState<{ col: number; desc: boolean } | null>(null);
  const rows = useMemo(() => (sort ? sortRows(table.rows, sort.col, sort.desc) : table.rows), [table.rows, sort]);
  const click = (col: number) => setSort((s) => ({ col, desc: s?.col === col ? !s.desc : true }));
  if (!table.rows.length) return null;
  const stick = stickColumn(table);
  const widths = columnWidths(table);
  const minWidth = widths.reduce((a, b) => a + b, 0);
  return (
    <div className="table fixed">
      <table style={{ minWidth }}>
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
            <tr key={r} className={rowZone(row)}>
              {row.map((cell, i) => (
                <td key={i} className={[i === stick ? "stick" : "", isNumeric(cell) ? "num" : ""].join(" ").trim() || undefined}>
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
