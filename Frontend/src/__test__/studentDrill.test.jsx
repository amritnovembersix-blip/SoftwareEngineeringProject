import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "../api.js";
import { studentPath } from "../components/ui.jsx";
import StudentPage from "../pages/StudentPage.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  const calls = ["concepts", "findings", "strengths", "classrooms", "students", "conceptHistory", "studentMeetings", "peerPairs"];
  const api = Object.fromEntries(calls.map((k) => [k, vi.fn()]));
  api.peerPairs.mockResolvedValue({ pairs: [], pending: 0 });
  return { ...real, api };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const finding = (id, assignment, title, date, summary) => ({
  id,
  summary,
  support_level: "developing",
  support_level_label: "Developing",
  confidence: 0.9,
  confidence_label: "High",
  standard_code: "9-10.W.3.A",
  strand: "Writing",
  concept: "Revise and Edit",
  assignment_id: assignment,
  assignment_title: title,
  submitted_at: date,
  evidence: [],
});

// Backend order: newest first.
const findings = [
  finding("f1", "a02@c1", "Persuasive letter", "2027-02-10", "Newest essay problem"),
  finding("f2", "a01@c1", "Personal narrative", "2027-01-20", "Older essay problem"),
];

function renderAt(url) {
  api.concepts.mockResolvedValue({ concepts: [], summary: {}, as_of: "2027-02-11" });
  api.findings.mockResolvedValue(findings);
  api.strengths.mockResolvedValue([]);
  api.classrooms.mockResolvedValue([{ id: "c1", name: "English 9, Period 1" }]);
  api.students.mockResolvedValue([]);
  api.studentMeetings.mockResolvedValue({ meetings: [] });
  api.conceptHistory.mockResolvedValue({ points: [] });
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/classrooms/:classroomId/students/:studentId/*" element={<StudentPage />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("student drill-down", () => {
  it("studentPath can open the findings for one assignment", () => {
    expect(studentPath("c1", "s1")).toBe("/classrooms/c1/students/s1");
    expect(studentPath("c1", "s1", { assignmentId: "a01@c1" })).toBe("/classrooms/c1/students/s1/findings?assignment=a01%40c1");
  });

  it("opens on the assignment named in the URL, with its title and date", async () => {
    renderAt("/classrooms/c1/students/s1/findings?assignment=a01%40c1");
    const heading = await screen.findByRole("heading", { name: /Personal narrative/ });
    expect(heading.textContent).toMatch(/Jan 20, 2027/);
    expect(screen.getByRole("combobox", { name: /assignment/i }).value).toBe("a01@c1");
  });

  it("falls back to the latest assignment when the URL names one the student doesn't have", async () => {
    renderAt("/classrooms/c1/students/s1/findings?assignment=zzz");
    expect(await screen.findByRole("heading", { name: /Persuasive letter/ })).toBeTruthy();
  });

  it("labels the tab count as the whole term", async () => {
    renderAt("/classrooms/c1/students/s1");
    expect(await screen.findByRole("link", { name: /flagged this term/i })).toBeTruthy();
  });

  it("puts every section in a tab under the summary, peer tutoring and meetings included", async () => {
    renderAt("/classrooms/c1/students/s1");
    const tabs = await screen.findByRole("navigation", { name: "Student views" });
    const names = within(tabs).getAllByRole("link").map((l) => l.textContent);
    expect(names.map((n) => n.replace(/\d+/g, "").trim())).toEqual([
      "Skills", "Flagged this term", "Strengths", "AI summary", "Peer tutoring", "Meetings",
    ]);
    expect(screen.queryByRole("heading", { name: "Meetings" })).toBeNull(); // not on the Skills tab
  });

  it("opens the peer tutoring tab from its own URL", async () => {
    renderAt("/classrooms/c1/students/s1/peer-tutoring");
    expect(await screen.findByRole("heading", { name: "Peer tutoring" })).toBeTruthy();
  });
});
