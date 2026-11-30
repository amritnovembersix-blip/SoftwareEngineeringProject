// the principal's home and the grade comparison page.
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import App from "../App.jsx";
import { api, saveSession } from "../api.js";
import GradeComparePage from "../pages/GradeComparePage.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  const calls = ["me", "dashboard", "notifications", "classrooms", "principalOverview", "gradeClasses"];
  return { ...real, api: Object.fromEntries(calls.map((k) => [k, vi.fn()])) };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  sessionStorage.clear();
  localStorage.clear();
});

const OVERVIEW = {
  totals: { classes: 3, students: 56, students_need_attention: 25, pending_pairs: 70, meetings_this_week: 1 },
  by_grade: [{ grade_level: 9, subject: "ela", classes: 3, students: 56, students_need_attention: 25 }],
  classes: [
    { classroom_id: "p1", name: "English 9, Period 1", grade_level: 9, subject: "ela", students: 18,
      students_need_attention: 14, pending_pairs: 42, improving: 0, declining: 3 },
    { classroom_id: "p2", name: "English 9, Period 2", grade_level: 9, subject: "ela", students: 18,
      students_need_attention: 11, pending_pairs: 28, improving: 21, declining: 1 },
  ],
};

function renderAppAs(role) {
  saveSession({ token: "t", id: 1, email: "x@sass.test", name: "Pat", role, teacher_id: role === "teacher" ? "t1" : null });
  localStorage.setItem("sass-guide-seen-1", "1");
  api.me.mockRejectedValue(new Error("offline"));
  api.classrooms.mockResolvedValue([{ id: "p1", name: "English 9, Period 1", grade_level: 9, subject: "ela" }]);
  api.notifications.mockResolvedValue([]);
  api.dashboard.mockResolvedValue({ user: { display_name: "Pat", role }, totals: {}, classrooms: [] });
  api.principalOverview.mockResolvedValue(OVERVIEW);
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <App />
    </MemoryRouter>
  );
}

describe("principal home", () => {
  it("leads with school totals and a row per grade", async () => {
    renderAppAs("admin");
    expect(await screen.findByRole("heading", { name: /school overview/i })).toBeTruthy();
    for (const [label, value] of [["Classes", "3"], ["Students", "56"], ["Students needing attention", "25"],
                                  ["Peer pairs to decide", "70"], ["Meetings this week", "1"]]) {
      const card = screen.getByText(label, { selector: ".stat-label" }).closest(".stat-card");
      expect(within(card).getByText(value)).toBeTruthy();
    }
    expect(screen.getByRole("link", { name: "Grade 9 English" }).getAttribute("href")).toBe("/grades/9");
    expect(screen.getByText("English 9, Period 2")).toBeTruthy();
    expect(api.dashboard).not.toHaveBeenCalled();
  });

  it("leaves the teacher's home as it was", async () => {
    renderAppAs("teacher");
    await screen.findByText(/Welcome/);
    expect(api.dashboard).toHaveBeenCalled();
    expect(api.principalOverview).not.toHaveBeenCalled();
  });
});

describe("grade comparison", () => {
  it("shows every class in the grade in one table", async () => {
    api.gradeClasses.mockResolvedValue({
      grade_level: 9, subject: "ela",
      classes: [
        { classroom_id: "p1", name: "English 9, Period 1", grade_level: 9, student_count: 18, students_needing_attention: 14,
          skill_statuses: { needs_attention: 79, emerging: 49, too_little_evidence: 144, secure: 412 },
          skill_trends: { improving: 0, steady: 446, declining: 3, unclear: 235 } },
        { classroom_id: "p2", name: "English 9, Period 2", grade_level: 9, student_count: 18, students_needing_attention: 11,
          skill_statuses: { needs_attention: 32, emerging: 57, too_little_evidence: 144, secure: 451 },
          skill_trends: { improving: 21, steady: 424, declining: 1, unclear: 238 } },
      ],
    });
    render(
      <MemoryRouter initialEntries={["/grades/9"]}>
        <Routes>
          <Route path="/grades/:grade" element={<GradeComparePage />} />
        </Routes>
      </MemoryRouter>
    );
    const rows = (await screen.findAllByRole("row")).slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[1]).getByText("21")).toBeTruthy();
    expect(api.gradeClasses).toHaveBeenCalledWith("9", "ela");
  });
});
