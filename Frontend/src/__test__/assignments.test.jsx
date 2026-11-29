import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api.js";
import {
  assignmentKey,
  groupFindingsByAssignment,
  loadFindingsByStudent,
  mergeAcrossClasses,
} from "../pages/assignments.js";
import ByAssignmentTab from "../pages/class/ByAssignmentTab.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { findings: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const f = (assignment, title, date, code = "9-10.W.3.A", concept = "Revise and Edit") => ({
  assignment_id: assignment,
  assignment_title: title,
  submitted_at: date,
  standard_code: code,
  concept,
});

const byStudent = {
  s1: [f("a02@p1", "Letter", "2027-02-10"), f("a02@p1", "Letter", "2027-02-10", "9-10.L.1.A", "Grammar"), f("a01@p1", "Narrative", "2027-01-20")],
  s2: [f("a02@p1", "Letter", "2027-02-11")],
  s3: [],
};

describe("assignment helpers", () => {
  it("assignmentKey drops the class suffix", () => {
    expect(assignmentKey("a03@1.01")).toBe("a03");
    expect(assignmentKey("plain")).toBe("plain");
  });

  it("groups a class's findings by assignment, newest first, with per-student counts", () => {
    const groups = groupFindingsByAssignment(byStudent);
    expect(groups.map((g) => g.id)).toEqual(["a02@p1", "a01@p1"]);
    expect(groups[0]).toMatchObject({ key: "a02", title: "Letter", total: 3 });
    expect(groups[0].students).toEqual([
      { student_id: "s1", count: 2 },
      { student_id: "s2", count: 1 },
    ]);
    expect(groups[0].skills[0]).toMatchObject({ code: "9-10.W.3.A", name: "Revise and Edit", count: 2 });
  });

  it("loadFindingsByStudent keeps the students whose call worked", async () => {
    api.findings.mockImplementation((id) => (id === "bad" ? Promise.reject(new Error("x")) : Promise.resolve([f("a", "A", "2027-01-01")])));
    const out = await loadFindingsByStudent(["s1", "bad"]);
    expect(Object.keys(out)).toEqual(["s1"]);
  });

  it("mergeAcrossClasses lists one entry per assignment with each class under it", () => {
    const merged = mergeAcrossClasses([
      { classroom: { id: "c1", name: "Period 1" }, groups: groupFindingsByAssignment(byStudent) },
      { classroom: { id: "c2", name: "Period 2" }, groups: [{ id: "a02@p2", key: "a02", title: "Letter", date: "2027-02-12", total: 5, students: [{}, {}] }] },
    ]);
    expect(merged.map((m) => m.key)).toEqual(["a02", "a01"]);
    expect(merged[0].classes).toEqual([
      { classroomId: "c1", name: "Period 1", assignmentId: "a02@p1", total: 3, studentCount: 2 },
      { classroomId: "c2", name: "Period 2", assignmentId: "a02@p2", total: 5, studentCount: 2 },
    ]);
  });
});

describe("ByAssignmentTab", () => {
  const students = [{ student_id: "s1" }, { student_id: "s2" }, { student_id: "s3" }];

  it("shows the newest assignment's students and most-flagged skills", async () => {
    api.findings.mockImplementation((id) => Promise.resolve(byStudent[id]));
    render(
      <MemoryRouter>
        <ByAssignmentTab ctx={{ classroomId: "c1", students }} />
      </MemoryRouter>
    );
    expect(await screen.findByRole("heading", { name: /Letter/ })).toBeTruthy();
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(3); // header + 2 students
    expect(screen.getByText(/Revise and Edit/)).toBeTruthy();
  });

  it("has an empty state when nothing has been reviewed", async () => {
    api.findings.mockResolvedValue([]);
    render(
      <MemoryRouter>
        <ByAssignmentTab ctx={{ classroomId: "c1", students }} />
      </MemoryRouter>
    );
    expect(await screen.findByText(/No reviewed assignments yet/)).toBeTruthy();
  });
});
