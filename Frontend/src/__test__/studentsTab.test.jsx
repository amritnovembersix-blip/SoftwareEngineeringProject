import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "../api.js";
import StudentsPage from "../pages/StudentsPage.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return {
    ...real,
    api: { classrooms: vi.fn(), students: vi.fn(), startReview: vi.fn(), reviewProgress: vi.fn() },
  };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  sessionStorage.clear();
});

const row = (student_id, review_status, reviewed_at = null, finding_count = 0) => ({
  student_id, review_status, reviewed_at, finding_count, submission_id: null,
  assignment_id: "a22@c1", assignment_title: "Rhetorical analysis", submitted_at: null,
});

function show(rows) {
  api.classrooms.mockResolvedValue([{ id: "c1", name: "English 9, Period 1", student_count: 3, reviewed_count: 2 }]);
  api.students.mockResolvedValue(rows);
  return render(
    <MemoryRouter initialEntries={["/classrooms/c1/students"]}>
      <Routes>
        <Route path="/classrooms/:classroomId/students" element={<StudentsPage />} />
      </Routes>
    </MemoryRouter>
  );
}

const rowOf = (id) => screen.getByText(id.slice(0, 8)).closest("tr");

describe("Students tab after a class review", () => {
  it("marks the students the last Review class reviewed as New, and shows who is still not reviewed", async () => {
    sessionStorage.setItem("sass-review-start-c1", "2027-03-26T10:00:00Z");
    show([
      row("aaaaaaaa1111", "succeeded", "2027-03-26T10:02:00Z", 7), // reviewed by the last run
      row("bbbbbbbb2222", "succeeded", "2027-03-20T09:00:00Z", 3), // reviewed earlier
      row("cccccccc3333", "not_reviewed"),
    ]);
    await screen.findByText("aaaaaaaa");
    expect(within(rowOf("aaaaaaaa1111")).getByText("New")).toBeTruthy();
    expect(within(rowOf("bbbbbbbb2222")).queryByText("New")).toBeNull();
    expect(within(rowOf("cccccccc3333")).getByText("Not reviewed yet")).toBeTruthy();
    expect(within(rowOf("cccccccc3333")).getByText("Rhetorical analysis")).toBeTruthy();
  });

  it("remembers when Review class was clicked", async () => {
    show([row("aaaaaaaa1111", "not_reviewed")]);
    api.startReview.mockResolvedValue({ run_id: "r1" });
    api.reviewProgress.mockResolvedValue({ run_id: "r1", status: "running", done: 0, total: 1, message: "Reviewing… 0 of 1 done." });
    await screen.findByText("aaaaaaaa");
    await userEvent.setup().click(screen.getByRole("button", { name: /Review class/ }));
    await waitFor(() => expect(sessionStorage.getItem("sass-review-start-c1")).toBeTruthy());
  });
});
