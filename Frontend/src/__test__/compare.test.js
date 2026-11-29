import { describe, expect, it } from "vitest";
import { compareSubtitle, defaultPair } from "../pages/compareDefaults.js";

describe("defaultPair", () => {
  it("prefers two sections of the same course", () => {
    const classes = [
      { id: "x", grade_level: 12, subject: "ela" },
      { id: "a", grade_level: 9, subject: "ela" },
      { id: "b", grade_level: 9, subject: "ela" },
    ];
    expect(defaultPair(classes)).toEqual(["a", "b"]);
  });

  it("prefers sections that have review data", () => {
    const classes = [
      { id: "empty", grade_level: 9, subject: "ela", review_source: null },
      { id: "p1", grade_level: 9, subject: "ela", review_source: "demo" },
      { id: "p2", grade_level: 9, subject: "ela", review_source: "ai" },
    ];
    expect(defaultPair(classes)).toEqual(["p1", "p2"]);
  });

  it("falls back to the first two classes", () => {
    expect(defaultPair([{ id: "a", grade_level: 9 }, { id: "b", grade_level: 12 }])).toEqual(["a", "b"]);
  });

  it("copes with one class or none", () => {
    expect(defaultPair([{ id: "a", grade_level: 9 }])).toEqual(["a", ""]);
    expect(defaultPair([])).toEqual(["", ""]);
  });
});

describe("compareSubtitle", () => {
  it("says 'your classes' to a teacher and 'any two classes' to the principal", () => {
    expect(compareSubtitle(false)).toMatch(/your classes/);
    expect(compareSubtitle(true)).toMatch(/any two classes/);
  });
});
