import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import SkillsGridTab, { shortLabel } from "../pages/class/SkillsGridTab.jsx";

afterEach(cleanup);

const cell = (concept_code, concept_name, status = "needs_attention") => ({
  concept_code,
  concept_name,
  strand: "Writing",
  status,
  current_level: 2,
  level_label: "Developing",
  trend: "steady",
});

const ctx = {
  classroomId: "c1",
  concepts: {
    byStudent: {
      s1: [
        { ...cell("9-10.W.2.A", "Use Precise Language and Domain-Specific Vocabulary"),
          concept_description: "Use precise language to manage the complexity of the topic." },
        cell("6.W.3.A", "Revise and Edit"),
      ],
    },
  },
};

const show = () =>
  render(
    <MemoryRouter>
      <SkillsGridTab ctx={ctx} />
    </MemoryRouter>
  );

describe("SkillsGridTab", () => {
  it("shortens long skill names for the column header", () => {
    expect(shortLabel({ concept_code: "6.W.3.A", concept_name: "Revise and Edit" })).toBe("Revise and Edit · 6");
    expect(
      shortLabel({ concept_code: "9-10.W.2.A", concept_name: "Use Precise Language and Domain-Specific Vocabulary" })
    ).toBe("Use Precise Langua… · 9–10");
  });

  it("puts the full skill name and code in the header's hover text", () => {
    show();
    const header = screen.getByText("Use Precise Langua… · 9–10").closest("th");
    expect(header.getAttribute("title")).toMatch(/Use Precise Language and Domain-Specific Vocabulary/);
    expect(header.getAttribute("title")).toMatch(/9-10\.W\.2\.A/);
    expect(header.getAttribute("title")).toMatch(/manage the complexity of the topic/);
  });

  it("shows the legend above the grid and has no count column", () => {
    show();
    const legend = screen.getByText(/M = Meets/);
    const table = screen.getByRole("table");
    expect(legend.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: /Struggling with/ })).not.toBeInTheDocument();
  });
});
