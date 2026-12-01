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

  it("after a review, See the new results shows only the newly reviewed students, and Show everyone undoes it", async () => {
    api.classrooms.mockResolvedValue([{ id: "c1", name: "English 9, Period 1", student_count: 2, reviewed_count: 1 }]);
    api.students
      .mockResolvedValueOnce([row("aaaaaaaa1111", "not_reviewed"), row("bbbbbbbb2222", "succeeded", "2026-01-01T00:00:00Z", 3)])
      .mockResolvedValue([row("aaaaaaaa1111", "succeeded", "2099-01-01T00:00:00Z", 6),
                          row("bbbbbbbb2222", "succeeded", "2026-01-01T00:00:00Z", 3)]);
    api.startReview.mockResolvedValue({ run_id: "r1" });
    api.reviewProgress.mockResolvedValue({
      run_id: "r1", status: "succeeded", done: 2, total: 2, completed: 1, skipped: 1, failed: 0, not_started: 0,
      message: "1 new essay reviewed; the other 1 were already reviewed.",
    });
    render(
      <MemoryRouter initialEntries={["/classrooms/c1/students"]}>
        <Routes>
          <Route path="/classrooms/:classroomId/students" element={<StudentsPage />} />
        </Routes>
      </MemoryRouter>
    );
    const user = userEvent.setup();
    await screen.findByText("aaaaaaaa");
    await user.click(screen.getByRole("button", { name: /Review class/ }));
    await user.click(await screen.findByRole("button", { name: "See the 1 new result" }));
    expect(screen.getByText("aaaaaaaa")).toBeTruthy();
    expect(screen.queryByText("bbbbbbbb")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Show everyone" }));
    expect(screen.getByText("bbbbbbbb")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Show everyone" })).toBeNull();
  });

  it("the progress bar counts only the new essays and shows how long it has been running", async () => {
    show([row("aaaaaaaa1111", "not_reviewed")]);
    api.startReview.mockResolvedValue({ run_id: "r1" });
    api.reviewProgress.mockResolvedValue({
      run_id: "r1", status: "running", done: 395, total: 396, completed: 0, skipped: 395, failed: 0,
      message: "Reviewing 1 new essay… 0 of 1 done (395 were already reviewed).",
    });
    await screen.findByText("aaaaaaaa");
    await userEvent.setup().click(screen.getByRole("button", { name: /Review class/ }));
    const bar = await screen.findByRole("progressbar");
    expect(bar.getAttribute("aria-valuenow")).toBe("0");
    expect(bar.getAttribute("aria-valuemax")).toBe("1");
    expect(screen.getByText(/0 of 1 new/)).toBeTruthy();
    expect(screen.getByText(/elapsed/)).toBeTruthy();
  });
});
