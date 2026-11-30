import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api.js";
import FindingsTab from "../pages/FindingsTab.jsx";
import { groupFindings, locationText, sortGroups } from "../pages/findings.js";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { respondToFinding: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const f = (id, code, concept, { support = "developing", confidence = 0.8, label = "High", condition = null,
                                summary = `${concept}: growth area in S2.`, assignment = "a1" } = {}) => ({
  id,
  standard_code: code,
  concept,
  strand: "Writing",
  standard_description: `Standard text for ${code}`,
  standard_detail: `Detail for ${code}`,
  support_level: support,
  support_level_label: support[0].toUpperCase() + support.slice(1),
  confidence,
  confidence_label: label,
  condition,
  summary,
  evidence: [{ paragraph: 2, reason: `Reason for ${id}` }],
  root_causes: [],
  assignment_id: assignment,
  assignment_title: "Letter",
  submitted_at: "2027-02-10",
  teacher_response: null,
  is_draft: true,
});

const FINDINGS = [
  f("r6", "6.W.3.A.a", "Revise and Edit", { confidence: 0.75, label: "Medium", condition: "weak transitions" }),
  f("r9a", "9-10.W.3.A.a", "Revise and Edit", { confidence: 0.9, label: "High", condition: "unclear opening" }),
  f("r9b", "9-10.W.3.A.c", "Revise and Edit", { confidence: 0.7, label: "Medium", support: "beginning" }),
  f("g5", "5.L.1.A.e", "Grammar", { confidence: 0.95, label: "High", support: "approaching", assignment: "a2" }),
];

describe("findings helpers", () => {
  it("groups a skill by grade level and standard, course grade first, with its top confidence", () => {
    const [revise] = groupFindings(FINDINGS);
    expect(revise.name).toBe("Revise and Edit");
    expect(revise.topConfidence).toBe(0.9);
    expect(revise.topConfidenceLabel).toBe("High");
    expect(revise.byGrade.map((g) => [g.grade, g.standards.map((s) => s.code)])).toEqual([
      ["9–10", ["9-10.W.3.A.a", "9-10.W.3.A.c"]],
      ["6", ["6.W.3.A.a"]],
    ]);
    expect(revise.byGrade[0].standards[0]).toMatchObject({
      description: "Standard text for 9-10.W.3.A.a",
      detail: "Detail for 9-10.W.3.A.a",
    });
  });

  it("sorts skills by how sure the AI is, or by support needed", () => {
    const groups = groupFindings(FINDINGS);
    expect(sortGroups(groups, "confidence").map((g) => g.name)).toEqual(["Grammar", "Revise and Edit"]);
    expect(sortGroups(groups, "support").map((g) => g.name)).toEqual(["Revise and Edit", "Grammar"]);
  });

  it("turns the AI's segment list into words", () => {
    expect(locationText("Grammar: growth area in S4.")).toBe("Seen in paragraph 4");
    expect(locationText("Grammar: growth area in S1, S2.")).toBe("Seen in paragraphs 1 and 2");
    expect(locationText("Grammar: growth area in S1, S2, S4.")).toBe("Seen in paragraphs 1, 2 and 4");
    expect(locationText("Something else entirely")).toBe("Something else entirely");
  });
});

const show = (props = {}) =>
  render(
    <MemoryRouter initialEntries={["/?assignment=all"]}>
      <FindingsTab findings={FINDINGS} canRespond onAnswered={vi.fn()} {...props} />
    </MemoryRouter>
  );

const group = (name) => screen.getByText(name, { selector: ".skill-title" }).closest("details");

describe("FindingsTab", () => {
  it("puts the skill the AI is surest about first, with its confidence and grade levels", () => {
    show();
    const titles = [...document.querySelectorAll("details .skill-title")].map((n) => n.textContent);
    expect(titles).toEqual(["Grammar", "Revise and Edit"]);
    const summary = group("Revise and Edit").querySelector("summary");
    expect(summary.textContent).toMatch(/High confidence/);
    expect(summary.textContent).toMatch(/Gr 6, 9–10/);
  });

  it("shows each standard's full text once and the evidence as a where / what table", () => {
    show();
    const box = group("Revise and Edit");
    expect(within(box).getAllByText(/Standard text for 9-10\.W\.3\.A\.a/)).toHaveLength(1);
    const table = within(box).getAllByRole("table")[0];
    expect(within(table).getByRole("columnheader", { name: "Where in the essay" })).toBeTruthy();
    expect(within(table).getByRole("columnheader", { name: "What the AI saw" })).toBeTruthy();
    expect(within(box).getAllByText(/Seen in paragraph 2/).length).toBeGreaterThan(0);
  });

  it("saves a disagreement on one finding, with the required reason", async () => {
    const onAnswered = vi.fn();
    api.respondToFinding.mockImplementation((id, body) =>
      Promise.resolve({ finding_id: id, stance: body.stance, stance_label: "Disagree", reason: body.reason }));
    show({ onAnswered });
    const user = userEvent.setup();
    const row = screen.getByText("Unclear opening", { selector: ".finding-condition" }).closest(".finding-row");
    await user.click(within(row).getByRole("button", { name: "Disagree" }));
    const save = within(row).getByRole("button", { name: "Save" });
    expect(save).toBeDisabled(); // a reason is required to disagree
    await user.type(within(row).getByRole("textbox"), "The opening is fine");
    await user.click(save);
    expect(api.respondToFinding).toHaveBeenCalledWith("r9a", { stance: "disagree", reason: "The opening is fine" });
    expect(onAnswered).toHaveBeenCalledWith("r9a", expect.objectContaining({ stance: "disagree" }));
  });

  it("can disagree with every finding for a skill at once", async () => {
    api.respondToFinding.mockImplementation((id, body) => Promise.resolve({ finding_id: id, ...body }));
    show();
    const user = userEvent.setup();
    const box = group("Revise and Edit");
    await user.click(within(box).getByRole("button", { name: "Disagree with all 3" }));
    const form = within(box).getByRole("group", { name: /Answer every finding/ });
    await user.type(within(form).getByRole("textbox"), "Not a revision problem");
    await user.click(within(form).getByRole("button", { name: "Save for all 3" }));
    const ids = api.respondToFinding.mock.calls.map(([id]) => id).sort();
    expect(ids).toEqual(["r6", "r9a", "r9b"]);
    expect(api.respondToFinding.mock.calls.every(([, b]) => b.stance === "disagree")).toBe(true);
  });

  it("is read-only without canRespond but still shows the teacher's answer", () => {
    const answered = FINDINGS.map((x) =>
      x.id === "g5" ? { ...x, teacher_response: { stance: "agree", stance_label: "Agree", reason: null } } : x);
    show({ findings: answered, canRespond: false });
    expect(screen.queryByRole("button", { name: "Disagree" })).toBeNull();
    expect(screen.queryByRole("button", { name: /with all/ })).toBeNull();
    expect(screen.getByText(/Teacher agreed/)).toBeTruthy();
  });
});
