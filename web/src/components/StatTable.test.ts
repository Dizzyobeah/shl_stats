import { describe, expect, it } from "vitest";
import { columnWidths, isNumeric, rowZone, sortKey, sortRows, stickColumn } from "./StatTable";
import type { Cell } from "@/lib/types";

const rows: Cell[][] = [
  [2, { text: "Örjan", href: "/shl/player/1" }, null],
  [10, "Anna", 91.5],
  [1, { text: "Åke" }, 88],
];

describe("StatTable sorting", () => {
  it("sorts numbers by value, best first on the first click", () => {
    expect(sortRows(rows, 0, true).map((r) => r[0])).toEqual([10, 2, 1]);
    expect(sortRows(rows, 0, false).map((r) => r[0])).toEqual([1, 2, 10]);
  });

  it("sorts names in Swedish order (Å before Ö, both after Z) whether linked or plain", () => {
    expect(sortRows(rows, 1, false).map((r) => sortKey(r[1]))).toEqual(["Anna", "Åke", "Örjan"]);
  });

  it("puts empty cells last in either direction", () => {
    expect(sortRows(rows, 2, true).map((r) => r[2])).toEqual([91.5, 88, null]);
    expect(sortRows(rows, 2, false).map((r) => r[2])).toEqual([88, 91.5, null]);
  });

  it("sorts a list of clubs by its text", () => {
    expect(sortKey([{ text: "SKE" }, { text: "HV71", href: "/shl/team/HV71" }])).toBe("SKE, HV71");
  });
});

describe("StatTable columns", () => {
  it("gives the same width to the same kind of column in every league: names, text, photo, numbers", () => {
    expect(columnWidths({ columns: ["Rank", "Foto", "Spelare", "LAG", "GP"], rows: [] })).toEqual([72, 64, 220, 260, 72]);
    expect(columnWidths({ columns: ["Rank", "Team", "GP"], rows: [] })).toEqual([72, 220, 72]);
    expect(columnWidths({ columns: ["Säsong", "Serie", "GP"], rows: [] })).toEqual([120, 260, 72]);  // a season and a series fit in their columns
  });
  it("sizes a number column to its header or its longest value, so nothing is cut", () => {
    expect(columnWidths({ columns: ["Resultat", "MIP", "Utfall"], rows: [["1-3", "2331:45", "W"]] })).toEqual([88, 79, 72]);
    expect(columnWidths({ columns: ["H/B"], rows: [["Hemma"]] })).toEqual([260]);  // home/away is a text column: it wraps
  });
  it("sticks the name column, else the first link column", () => {
    expect(stickColumn({ columns: ["Rank", "Spelare"], rows: [[1, "Ann"]] })).toBe(1);
    expect(stickColumn({ columns: ["Rank", "X"], rows: [[1, { text: "a", href: "/x" }]] })).toBe(1);
  });
});

describe("StatTable numbers", () => {
  it("keeps numbers, times and results on one line, text wraps", () => {
    expect(isNumeric(42)).toBe(true);
    expect(isNumeric("2331:45")).toBe(true);
    expect(isNumeric("3-0")).toBe(true);
    expect(isNumeric("Hemma")).toBe(false);
    expect(isNumeric([{ text: "SKE" }])).toBe(false);
    expect(isNumeric(null)).toBe(false);
  });
});

describe("StatTable zones", () => {
  it("marks a row with the zone of its club cell, and leaves a row outside every zone unmarked", () => {
    expect(rowZone([7, { text: "Luleå", zone: "qualify" }, 20])).toBe("zone-qualify");
    expect(rowZone([1, { text: "Frölunda", zone: "final" }])).toBe("zone-final");
    expect(rowZone([11, { text: "Örebro" }, 3])).toBeUndefined();
  });
});
