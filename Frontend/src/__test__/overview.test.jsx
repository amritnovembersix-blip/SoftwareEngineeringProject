import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api.js";
import OverviewTab from "../pages/class/OverviewTab.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { standards: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const struggling = (concept_code, concept_name) => ({
  concept_code,
  concept_name,
  strand: "Writing",
  status: "needs_attention",
  current_level: 2,
  level_label: "Developing",
  trend: "steady",
});

const revise = (code) => ({
  ...struggling(code, "Revise and Edit"),
  concept_description: "Review, revise, and edit writing.",
  parts: [
    { code: `${code}.a`, detail: "Organization and content" },
    { code: `${code}.b`, detail: "Word choice and style" },
  ],
});

const ctx = {
  classroomId: "c1",
  classroom: { student_count: 2 },
  concepts: {
    byStudent: {
      s1: [
        struggling("6.W.3.A", "Revise and Edit"),
        struggling("7.W.3.A", "Revise and Edit"),
        struggling("9-10.W.3.A", "Revise and Edit"),
        struggling("9-10.L.1.A", "Grammar"),
      ],
      s2: [revise("9-10.W.3.A")],
    },
  },
};

const show = () =>
  render(
    <MemoryRouter>
      <OverviewTab ctx={ctx} />
    </MemoryRouter>
  );

describe("OverviewTab", () => {
  it("counts skills, not standard codes, in Who needs help", () => {
    api.standards.mockResolvedValue({ standards: [], total: 0 });
    show();
    const table = screen.getByRole("table");
    const row = within(table).getAllByRole("row")[1]; // s1: Revise and Edit at 3 grades + Grammar
    expect(within(row).getAllByRole("cell")[1]).toHaveTextContent(/^2$/);
  });

  it("says what the standard asks for under each skill to reteach, from the concept data", () => {
    show();
    expect(screen.getByText("Review, revise, and edit writing.")).toBeInTheDocument();
    expect(screen.getByText("Organization and content")).toBeInTheDocument();
    expect(screen.getByText("Word choice and style")).toBeInTheDocument();
    expect(api.standards).not.toHaveBeenCalled();
  });
});
