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
  return { ...real, api: { findings: vi.fn(), assignments: vi.fn(), assignmentSummary: vi.fn() } };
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
      { student_id: "s1", count: 2, skills: 2 },
      { student_id: "s2", count: 1, skills: 1 },
    ]);
    expect(groups[0].skills[0]).toMatchObject({ code: "9-10.W.3.A", name: "Revise and Edit", count: 2 });
    expect(groups[0].skillGroups).toEqual([
      { name: "Revise and Edit", grades: ["9–10"], students: 2 },
      { name: "Grammar", grades: ["9–10"], students: 1 },
    ]);
  });

  it("loadFindingsByStudent keeps the students whose call worked", async () => {
    api.findings.mockImplementation((id) => (id === "bad" ? Promise.reject(new Error("x")) : Promise.resolve([f("a", "A", "2027-01-01")])));
    const out = await loadFindingsByStudent(["s1", "bad"]);
    expect(Object.keys(out)).toEqual(["s1"]);
  });

  it("loadFindingsByStudent asks for one class's work when given the class", async () => {
    api.findings.mockResolvedValue([]);
    await loadFindingsByStudent(["s1"], "c1");
    expect(api.findings).toHaveBeenCalledWith("s1", undefined, { classroomId: "c1" });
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
    api.assignmentSummary.mockRejectedValue(new Error("not here"));
    api.findings.mockImplementation((id) => Promise.resolve(byStudent[id]));
    api.assignments.mockResolvedValue({ assignments: [{ assignment_id: "a02@p1", title: "Letter", due_at: "2027-02-12T23:59:00Z" }] });
    render(
      <MemoryRouter>
        <ByAssignmentTab ctx={{ classroomId: "c1", students }} />
      </MemoryRouter>
    );
    expect(await screen.findByRole("heading", { name: /Letter/ })).toBeTruthy();
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(3); // header + 2 students
    // s1 has two skills flagged on the Letter (Revise and Edit, Grammar): counted as skills, not findings
    expect(within(within(table).getAllByRole("row")[1]).getAllByRole("cell")[1]).toHaveTextContent(/^2$/);
    expect(screen.getByText(/Revise and Edit/)).toBeTruthy();
    expect(await screen.findByText(/Due Feb 12, 2027/)).toBeTruthy();
    expect(api.findings).toHaveBeenCalledWith("s1", undefined, { classroomId: "c1" });
  });

  it("tells the assignment's story: type, module, focus skills, students and a bar per skill", async () => {
    // s1 also has Revise and Edit at grade 6: 3 findings, but 2 skills
    const more = { ...byStudent, s1: [...byStudent.s1, f("a02@p1", "Letter", "2027-02-10", "6.W.3.A", "Revise and Edit")] };
    api.findings.mockImplementation((id) => Promise.resolve(more[id]));
    api.assignments.mockResolvedValue({
      assignments: [
        { assignment_id: "a02@p1", title: "Letter", due_at: null, module: "Voices of Freedom" },
        { assignment_id: "a01@p1", title: "Narrative", due_at: null, module: "Choices and Consequences" },
      ],
    });
    api.assignmentSummary.mockResolvedValue({
      assignment: { assignment_id: "a02@p1", title: "Letter", submission_type: "essay", due_at: null,
                    module: "Voices of Freedom", targets: ["9-10.W.3.A"] },
      students_reviewed: 3,
      students_flagged: 2,
      skills: [
        { concept_code: "9-10.W.3.A", skill_code: "W.3.A", concept_name: "Revise and Edit", strand: "Writing",
          focus: true, meets: 1, growth_area: 2, not_evident: 0 },
        { concept_code: "9-10.L.1.A", skill_code: "L.1.A", concept_name: "Grammar", strand: "Language",
          focus: false, meets: 2, growth_area: 1, not_evident: 0 },
        { concept_code: "9-10.RI.2.C", skill_code: "RI.2.C", concept_name: "Historical Context", strand: "Reading",
          focus: true, meets: 0, growth_area: 0, not_evident: 3 },
      ],
    });
    render(
      <MemoryRouter>
        <ByAssignmentTab ctx={{ classroomId: "c1", students }} />
      </MemoryRouter>
    );
    expect(await screen.findByText("Essay")).toBeTruthy();
    expect(screen.getByText(/Unit: Voices of Freedom/)).toBeTruthy();
    expect(screen.getByText(/Focus skills:/)).toBeTruthy();
    expect(screen.getByText("not shown by anyone")).toBeTruthy();
    expect(screen.getByText("2 of 3")).toBeTruthy(); // students with a growth area
    expect(screen.getByRole("img", { name: /Revise and Edit · Gr 9–10: 1 meets, 2 growth area, 0 not evident/ })).toBeTruthy();
    expect(screen.getByRole("group", { name: "Voices of Freedom" })).toBeTruthy(); // picker grouped by module
    expect(api.assignmentSummary).toHaveBeenCalledWith("c1", "a02@p1");
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(within(rows[1]).getAllByRole("cell")[1]).toHaveTextContent(/^2$/);
  });

  it("has an empty state when nothing has been reviewed", async () => {
    api.findings.mockResolvedValue([]);
    api.assignments.mockResolvedValue({ assignments: [] });
    render(
      <MemoryRouter>
        <ByAssignmentTab ctx={{ classroomId: "c1", students }} />
      </MemoryRouter>
    );
    expect(await screen.findByText(/No reviewed assignments yet/)).toBeTruthy();
  });
});
