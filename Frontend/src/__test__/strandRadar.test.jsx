import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { StrandRadar, strandLevels } from "../components/charts.jsx";

afterEach(cleanup);

const c = (strand, status, current_level) => ({ concept_code: "x", strand, status, current_level });
const LIST = [
  c("Writing", "needs_attention", 3),
  c("Writing", "emerging", 1),
  c("Language", "secure", 0),
  c("Language", "too_little_evidence", null),
  c("Reading Literary Text", "emerging", 1),
];

describe("strandLevels", () => {
  it("averages the latest level per strand over skills with enough work", () => {
    expect(strandLevels(LIST)).toEqual([
      { strand: "Language", level: 0, label: "Meets", assessed: 1, needsAttention: 0 },
      { strand: "Reading Literary Text", level: 1, label: "Approaching", assessed: 1, needsAttention: 0 },
      { strand: "Writing", level: 2, label: "Developing", assessed: 2, needsAttention: 1 },
    ]);
  });
});

describe("StrandRadar", () => {
  it("draws one axis per strand with a text description", () => {
    const { container } = render(<StrandRadar concepts={LIST} />);
    const chart = screen.getByRole("img", { name: /Writing: Developing/ });
    expect(chart.getAttribute("aria-label")).toMatch(/Language: Meets/);
    // long strand names get a short axis label, with the full name as its hover title
    const labels = [...container.querySelectorAll(".radar-label")];
    const lit = labels.find((t) => t.querySelector("title")?.textContent === "Reading Literary Text");
    expect(lit.textContent).toBe("Reading Literary TextLiterature");
  });

  it("draws nothing with fewer than three strands", () => {
    const { container } = render(<StrandRadar concepts={LIST.filter((x) => x.strand !== "Language")} />);
    expect(container.querySelector("svg")).toBeNull();
  });
});
