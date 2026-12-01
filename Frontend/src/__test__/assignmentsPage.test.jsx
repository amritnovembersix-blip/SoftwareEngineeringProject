import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api.js";
import AssignmentsPage from "../pages/AssignmentsPage.jsx";
import { groupByModule, mergeAssignmentRows } from "../pages/assignments.js";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { classrooms: vi.fn(), assignments: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const row = (id, cls, over = {}) => ({
  assignment_id: `${id}@${cls}`,
  title: `Title ${id}`,
  submission_type: "essay",
  due_at: "2027-03-26T23:59:00Z",
  module: "Voices of Freedom",
  submissions: 18,
  reviewed: 18,
  focus: [
    { concept_code: "9-10.RI.1.A", concept_name: "Development", reviewed: true },
    { concept_code: "9-10.RI.3.A", concept_name: "Texts/Forms", reviewed: false },
  ],
  students_flagged: 17,
  top_skills: [
    { concept_name: "Revise/Edit", grades: ["3", "5"], students: 13 },
    { concept_name: "Craft and Meaning", grades: ["7", "9-10"], students: 9 },
  ],
  ...over,
});

const CLASSES = [
  { id: "p1", name: "English 9, Period 1" },
  { id: "p2", name: "English 9, Period 2" },
];
const ROWS = {
  p1: [
    row("a22", "p1"),
    row("a01", "p1", { title: "Title a01", submission_type: "quiz", due_at: "2027-01-14T23:59:00Z",
                       module: "Choices and Consequences", students_flagged: 4, top_skills: [] }),
  ],
  p2: [row("a22", "p2", { students_flagged: 12, reviewed: 17 })],
};

describe("assignment list helpers", () => {
  it("lists an assignment once with every class that has it", () => {
    const items = mergeAssignmentRows(CLASSES.map((c) => ({ classroom: c, rows: ROWS[c.id] })));
    expect(items.map((a) => a.key)).toEqual(["a22", "a01"]);
    expect(items[0]).toMatchObject({ title: "Title a22", type: "essay", module: "Voices of Freedom" });
    expect(items[0].classes.map((c) => [c.name, c.students_flagged])).toEqual([
      ["English 9, Period 1", 17],
      ["English 9, Period 2", 12],
    ]);
  });

  it("groups assignments by unit, the unit with the newest work first", () => {
    const items = mergeAssignmentRows(CLASSES.map((c) => ({ classroom: c, rows: ROWS[c.id] })));
    expect(groupByModule(items).map((g) => [g.module, g.items.length])).toEqual([
      ["Voices of Freedom", 1],
      ["Choices and Consequences", 1],
    ]);
  });
});

function renderPage() {
  api.classrooms.mockResolvedValue(CLASSES);
  api.assignments.mockImplementation((id) => Promise.resolve({ classroom_id: id, assignments: ROWS[id] }));
  return render(
    <MemoryRouter>
      <AssignmentsPage />
    </MemoryRouter>
  );
}

describe("AssignmentsPage", () => {
  it("tells each assignment's story: type, due date, focus skills and each class's results", async () => {
    renderPage();
    const card = await screen.findByRole("region", { name: "Title a22" });
    expect(within(card).getByText("Essay")).toBeTruthy();
    expect(within(card).getByText(/Due Mar 26, 2027/)).toBeTruthy();
    expect(within(card).getByText(/Development/)).toBeTruthy();
    expect(within(card).getByText(/Texts\/Forms \(not reviewed by SASS\)/)).toBeTruthy();
    const rows = within(card).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByRole("link", { name: "English 9, Period 1" }).getAttribute("href")).toBe(
      "/classrooms/p1/assignments?assignment=a22%40p1"
    );
    expect(within(rows[0]).getByText("17 of 18")).toBeTruthy();
    expect(within(rows[0]).getByText(/Revise\/Edit/)).toBeTruthy();
    expect(within(rows[0]).getByText(/Gr 3, 5/)).toBeTruthy();
    expect(within(rows[1]).getByText("12 of 17")).toBeTruthy();
    expect(api.assignments).toHaveBeenCalledTimes(2); // one call per class
  });

  it("opens the newest unit and folds the older ones", async () => {
    renderPage();
    const newest = await screen.findByRole("group", { name: /Voices of Freedom/ });
    const older = screen.getByRole("group", { name: /Choices and Consequences/ });
    expect(newest.hasAttribute("open")).toBe(true);
    expect(older.hasAttribute("open")).toBe(false);
  });

  it("filters by type and by title", async () => {
    renderPage();
    await screen.findByRole("region", { name: "Title a22" });
    const user = userEvent.setup();
    await user.selectOptions(screen.getByRole("combobox", { name: "Type" }), "quiz");
    expect(screen.queryByRole("region", { name: "Title a22" })).toBeNull();
    expect(screen.getByRole("region", { name: "Title a01" })).toBeTruthy();
    await user.selectOptions(screen.getByRole("combobox", { name: "Type" }), "");
    await user.type(screen.getByRole("searchbox", { name: "Find an assignment" }), "a22");
    expect(screen.getByRole("region", { name: "Title a22" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Title a01" })).toBeNull();
  });
});
