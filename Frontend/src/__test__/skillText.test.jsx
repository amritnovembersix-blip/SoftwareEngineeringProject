import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "../api.js";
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

const REVISE = "Develop and strengthen writing by revising and editing.";

describe("Skills tab", () => {
  it("shows the full standard from the concept itself when a skill is opened, even with no finding", async () => {
    api.concepts.mockResolvedValue({
      as_of: "2027-02-11",
      summary: { needs_attention: 1 },
      concepts: [{ concept_code: "9-10.W.3.A", concept_name: "Revise and Edit", strand: "Writing", status: "needs_attention",
                   concept_description: REVISE,
                   parts: [{ code: "9-10.W.3.A.a", detail: "Organization and content" }] }],
    });
    api.findings.mockResolvedValue([]);
    api.strengths.mockResolvedValue([]);
    api.classrooms.mockResolvedValue([]);
    api.students.mockResolvedValue([]);
    api.studentMeetings.mockResolvedValue({ meetings: [] });
    api.conceptHistory.mockResolvedValue([]);
    render(
      <MemoryRouter initialEntries={["/classrooms/c1/students/s1"]}>
        <Routes>
          <Route path="/classrooms/:classroomId/students/:studentId/*" element={<StudentPage />} />
        </Routes>
      </MemoryRouter>
    );
    await userEvent.click(await screen.findByRole("button", { expanded: false }));
    expect(screen.getByText(REVISE)).toBeTruthy();
    expect(screen.getByText("Organization and content")).toBeTruthy();
  });
});
