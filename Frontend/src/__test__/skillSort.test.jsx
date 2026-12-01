import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "../api.js";
import StudentPage, { sortSkills } from "../pages/StudentPage.jsx";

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

const c = (concept_code, concept_name, status, current_level) => ({
  concept_code, concept_name, status, current_level, strand: "Writing", level_label: "x", trend: "steady",
});
const LIST = [
  c("9-10.W.1.A", "Approaching one", "emerging", 1),
  c("3.L.1.A", "No data A", "too_little_evidence", null),
  c("6.W.3.A", "Struggling", "needs_attention", 2),
  c("9-10.W.2.A", "Secure one", "secure", 0),
  c("7.W.3.A", "Worse struggling", "needs_attention", 3),
];

describe("sortSkills", () => {
  it("puts the skills needing the most help first", () => {
    expect(sortSkills(LIST, "help").map((x) => x.concept_name)).toEqual([
      "Worse struggling", "Struggling", "Approaching one", "Secure one", "No data A",
    ]);
  });
  it("can sort by grade level and by name", () => {
    expect(sortSkills(LIST, "grade").map((x) => x.concept_code)).toEqual([
      "3.L.1.A", "6.W.3.A", "7.W.3.A", "9-10.W.1.A", "9-10.W.2.A",
    ]);
    expect(sortSkills(LIST, "name")[0].concept_name).toBe("Approaching one");
  });
});

describe("Skills tab sorting", () => {
  it("hides skills without enough work behind a button at the bottom", async () => {
    api.concepts.mockResolvedValue({ as_of: "2027-02-11", summary: { needs_attention: 0 }, concepts: LIST });
    for (const k of ["findings", "strengths", "conceptHistory", "students"]) api[k].mockResolvedValue([]);
    api.classrooms.mockResolvedValue([{ id: "c1", name: "English 9" }]);
    api.studentMeetings.mockResolvedValue({ meetings: [] });
    render(
      <MemoryRouter initialEntries={["/classrooms/c1/students/s1"]}>
        <Routes>
          <Route path="/classrooms/:classroomId/students/:studentId/*" element={<StudentPage />} />
        </Routes>
      </MemoryRouter>
    );
    await screen.findByText("Approaching one");
    // all skills, in "needs help first" order, until the no-data ones
    expect(screen.queryByText("No data A")).toBeNull();
    const more = screen.getByRole("button", { name: /1 skill without enough work yet/ });
    await userEvent.setup().click(more);
    expect(screen.getByText("No data A")).toBeTruthy();
    expect(screen.getByRole("combobox", { name: /Sort/ })).toHaveValue("help");
  });
});
