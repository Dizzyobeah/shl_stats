import { describe, expect, it } from "vitest";
import { cellClass, columnWidths, sortKey, sortRows } from "./StatTable";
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

describe("StatTable alignment", () => {
  it("right-aligns numbers, except in a left-aligned table (the standings), and keeps the name column sticky", () => {
    expect(cellClass(2, 1, true)).toBe("n");
    expect(cellClass(2, 1, true, true)).toBeUndefined();
    expect(cellClass(1, 1, false, true)).toBe("stick");
  });
});

describe("StatTable fixed columns", () => {
  it("gives every column but the name column the same width, so two tables line up", () => {
    expect(columnWidths(4, 1)).toEqual([72, null, 72, 72]);
  });
});
