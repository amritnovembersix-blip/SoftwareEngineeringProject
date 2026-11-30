// a student account's view (FR8, FR10).
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import App from "../App.jsx";
import { api, saveSession } from "../api.js";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  const calls = ["me", "classrooms", "concepts", "findings", "strengths", "conceptHistory", "notifications",
                 "students", "studentMeetings"];
  return { ...real, api: Object.fromEntries(calls.map((k) => [k, vi.fn()])) };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  sessionStorage.clear();
  localStorage.clear();
});

const ME = { token: "t", id: 9, email: "student@sass.test", name: "Student", role: "student", teacher_id: null,
             student_id: "s-me-123456" };

function renderAsStudent(classes = [{ id: "c1", name: "English 9, Period 1", grade_level: 9, subject: "ela" }]) {
  saveSession(ME);
  api.me.mockRejectedValue(new Error("offline"));
  api.classrooms.mockResolvedValue(classes);
  api.concepts.mockResolvedValue({ as_of: "2027-02-11", summary: { needs_attention: 0 }, concepts: [] });
  api.findings.mockResolvedValue([]);
  api.strengths.mockResolvedValue([]);
  api.conceptHistory.mockResolvedValue([]);
  api.notifications.mockResolvedValue([]);
  api.studentMeetings.mockResolvedValue({ meetings: [] });
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <App />
    </MemoryRouter>
  );
}

describe("student view", () => {
  it("lands on My progress for their own record in their class", async () => {
    renderAsStudent();
    expect(await screen.findByRole("heading", { name: "My progress" })).toBeTruthy();
    await waitFor(() => expect(api.concepts).toHaveBeenCalledWith("s-me-123456", "c1"));
    expect(api.students).not.toHaveBeenCalled(); // the class list is teacher-only
  });

  it("has no meetings section and never asks for meetings", async () => {
    renderAsStudent();
    await screen.findByRole("heading", { name: "My progress" });
    expect(screen.queryByText(/Meetings/)).toBeNull();
    expect(api.studentMeetings).not.toHaveBeenCalled();
  });

  it("has no class navigation or previous/next", async () => {
    renderAsStudent();
    await screen.findByRole("heading", { name: "My progress" });
    expect(screen.queryByText("My classes")).toBeNull();
    expect(screen.queryByRole("button", { name: /previous/i })).toBeNull();
    expect(screen.getByText("Student", { selector: ".user-text span" })).toBeTruthy();
  });

  it("shows the usage guide on first visit only", async () => {
    renderAsStudent();
    expect(await screen.findByRole("dialog", { name: /welcome to sass/i })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: /got it/i }));
    expect(screen.queryByRole("dialog", { name: /welcome to sass/i })).toBeNull();
    cleanup();
    renderAsStudent();
    await screen.findByRole("heading", { name: "My progress" });
    expect(screen.queryByRole("dialog", { name: /welcome to sass/i })).toBeNull();
  });

  it("says so when the student isn't in a class", async () => {
    renderAsStudent([]);
    expect(await screen.findByText(/You're not in a class yet/)).toBeTruthy();
  });
});
