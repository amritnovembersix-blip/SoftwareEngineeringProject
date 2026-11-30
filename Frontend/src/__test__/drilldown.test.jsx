import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "../api.js";
import SkillsGridTab from "../pages/class/SkillsGridTab.jsx";
import SkillPage from "../pages/class/SkillPage.jsx";
import FindingsTab from "../pages/FindingsTab.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { conceptHistory: vi.fn(), respondToFinding: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const concept = (status, level) => ({
  concept_code: "9-10.W.3.A", concept_name: "Revise and Edit", strand: "Writing", status, current_level: level,
  level_label: ["Meets", "Approaching", "Developing", "Beginning"][level], trend: "steady",
  concept_description: "Review, revise, and edit writing.", parts: [{ code: "9-10.W.3.A.a", detail: "Organization" }],
});
const ctx = {
  classroomId: "c1",
  concepts: { byStudent: { s1: [concept("needs_attention", 2)], s2: [concept("secure", 0)] } },
};
const point = (aid, title, week, level) => ({
  submission_id: `${aid}-sub`, assignment_id: aid, assignment_title: title, week_start: week, level,
  level_label: ["Meets", "Approaching", "Developing", "Beginning"][level],
});
const HISTORY = {
  s1: [{ concept_code: "9-10.W.3.A", points: [point("a1@c1", "Narrative", "2027-01-11", 2), point("a2@c1", "Letter", "2027-01-18", 3)] }],
  s2: [{ concept_code: "9-10.W.3.A", points: [point("a2@c1", "Letter", "2027-01-18", 0)] }],
};

describe("skill grid drill-down", () => {
  it("opens a student's level on each assignment when a square is clicked", async () => {
    api.conceptHistory.mockImplementation((sid) => Promise.resolve(HISTORY[sid]));
    render(<MemoryRouter><SkillsGridTab ctx={ctx} /></MemoryRouter>);
    const user = userEvent.setup();
    await user.click(screen.getAllByRole("button", { name: /Revise and Edit.*Developing/ })[0]);
    expect(api.conceptHistory).toHaveBeenCalledWith("s1", { classroomId: "c1", conceptCode: "9-10.W.3.A" });
    const panel = await screen.findByRole("region", { name: /Revise and Edit/ });
    const link = within(panel).getByRole("link", { name: /Letter/ });
    expect(link.getAttribute("href")).toBe(
      "/classrooms/c1/students/s1/findings?assignment=a2%40c1&skill=Revise%20and%20Edit"
    );
  });

  it("links each column to the skill's own page", () => {
    render(<MemoryRouter><SkillsGridTab ctx={ctx} /></MemoryRouter>);
    const header = screen.getByRole("link", { name: /Revise and Edit/ });
    expect(header.getAttribute("href")).toBe("/classrooms/c1/skills/9-10.W.3.A");
  });
});

describe("SkillPage", () => {
  it("shows every student against every assignment for one skill, with the standard", async () => {
    api.conceptHistory.mockImplementation((sid) => Promise.resolve(HISTORY[sid]));
    render(
      <MemoryRouter initialEntries={["/classrooms/c1/skills/9-10.W.3.A"]}>
        <Routes>
          <Route path="/classrooms/:classroomId/skills/:conceptCode" element={<SkillPage ctx={ctx} />} />
        </Routes>
      </MemoryRouter>
    );
    expect(await screen.findByRole("heading", { name: /Revise and Edit/ })).toBeTruthy();
    expect(screen.getByText("Review, revise, and edit writing.")).toBeTruthy();
    const table = await screen.findByRole("table");
    const head = within(table).getAllByRole("columnheader").map((h) => h.textContent);
    expect(head.join("|")).toMatch(/Narrative.*Letter/);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    const s1 = rows.find((r) => within(r).queryByText("s1"));
    const cell = within(s1).getByRole("link", { name: /Beginning/ });
    expect(cell.getAttribute("href")).toBe("/classrooms/c1/students/s1/findings?assignment=a2%40c1&skill=Revise%20and%20Edit");
  });
});

describe("FindingsTab opened on a skill", () => {
  const f = (id, concept, code) => ({
    id, concept, standard_code: code, strand: "Writing", support_level: "developing", support_level_label: "Developing",
    confidence: 0.8, confidence_label: "High", summary: `${concept}: growth area in S1.`, evidence: [],
    assignment_id: "a1", assignment_title: "Letter", submitted_at: "2027-01-18", teacher_response: null,
  });
  it("opens the named skill and folds the others", () => {
    render(
      <MemoryRouter initialEntries={["/?assignment=a1&skill=Grammar"]}>
        <FindingsTab findings={[f("1", "Revise and Edit", "9-10.W.3.A.a"), f("2", "Grammar", "5.L.1.A.e")]} />
      </MemoryRouter>
    );
    const open = (name) => screen.getByText(name, { selector: ".skill-title" }).closest("details").hasAttribute("open");
    expect(open("Grammar")).toBe(true);
    expect(open("Revise and Edit")).toBe(false);
  });
});
