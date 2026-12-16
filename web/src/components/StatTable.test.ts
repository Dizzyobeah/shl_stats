import { describe, expect, it } from "vitest";
import { columnWidths, plainText, sortKey, sortRows, stickColumn } from "./StatTable";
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
    expect(columnWidths(["Rank", "Foto", "Spelare", "LAG", "GP"])).toEqual([72, 52, 220, 260, 72]);
    expect(columnWidths(["Rank", "Team", "GP"])).toEqual([72, 220, 72]);
    expect(columnWidths(["Säsong", "Serie", "GP"])).toEqual([120, 260, 72]);  // a season and a series fit in their columns
  });
  it("sticks the name column, else the first link column", () => {
    expect(stickColumn({ columns: ["Rank", "Spelare"], rows: [[1, "Ann"]] })).toBe(1);
    expect(stickColumn({ columns: ["Rank", "X"], rows: [[1, { text: "a", href: "/x" }]] })).toBe(1);
  });
});

describe("StatTable cell text", () => {
  it("gives the whole text of a cell for its tooltip, a club list joined", () => {
    expect(plainText([{ text: "Piteå HC" }, { text: "Kalix HC" }])).toBe("Piteå HC, Kalix HC");
    expect(plainText(null)).toBe("");
    expect(plainText(42)).toBe("42");
  });
});
