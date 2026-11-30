import { describe, expect, it } from "vitest";
import { groupByCourse } from "../components/courseGroups.js";

describe("groupByCourse", () => {
  it("groups sections under their course, lowest grade first", () => {
    const groups = groupByCourse([
      { id: "e12a", name: "English 12, Period 3", grade_level: 12, subject: "ela" },
      { id: "e9a", name: "English 9, Period 1", grade_level: 9, subject: "ela" },
      { id: "e9b", name: "English 9, Period 2", grade_level: 9, subject: "ela" },
    ]);
    expect(groups.map((g) => g.label)).toEqual(["English 9", "English 12"]);
    expect(groups[0].classes.map((c) => c.id)).toEqual(["e9a", "e9b"]);
  });

  it("names an unknown subject by its code", () => {
    expect(groupByCourse([{ id: "m", grade_level: 7, subject: "math" }])[0].label).toBe("MATH 7");
  });

  it("returns nothing for no classes", () => {
    expect(groupByCourse([])).toEqual([]);
  });
});
