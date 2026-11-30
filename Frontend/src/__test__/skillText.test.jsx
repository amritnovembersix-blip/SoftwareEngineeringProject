import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "../api.js";
import StudentPage from "../pages/StudentPage.jsx";
import { conceptDescriptions } from "../pages/standards.js";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  const calls = ["concepts", "findings", "strengths", "classrooms", "students", "conceptHistory"];
  return { ...real, api: Object.fromEntries(calls.map((k) => [k, vi.fn()])) };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const REVISE = "Develop and strengthen writing by revising and editing.";

describe("conceptDescriptions", () => {
  it("maps each concept to its standard's description from findings and strengths", () => {
    const map = conceptDescriptions(
      [{ standard_code: "9-10.W.3.A.a", standard_description: REVISE }],
      [{ standard_code: "5.L.1.A.b", standard_description: "Use correct grammar." }]
    );
    expect(map).toEqual({ "9-10.W.3.A": REVISE, "5.L.1.A": "Use correct grammar." });
  });

  it("ignores rows without a description", () => {
    expect(conceptDescriptions([{ standard_code: "6.W.3.A.a" }], null)).toEqual({});
  });
});

describe("Skills tab", () => {
  it("shows the full standard when a skill is opened", async () => {
    api.concepts.mockResolvedValue({
      as_of: "2027-02-11",
      summary: { needs_attention: 1 },
      concepts: [{ concept_code: "9-10.W.3.A", concept_name: "Revise and Edit", strand: "Writing", status: "needs_attention" }],
    });
    api.findings.mockResolvedValue([
      { id: "f1", standard_code: "9-10.W.3.A.a", standard_description: REVISE, assignment_id: "a", assignment_title: "A", submitted_at: "2027-02-10", evidence: [] },
    ]);
    api.strengths.mockResolvedValue([]);
    api.classrooms.mockResolvedValue([]);
    api.students.mockResolvedValue([]);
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
  });
});
