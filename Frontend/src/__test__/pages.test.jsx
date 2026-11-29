import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api.js";
import FindingCard from "../components/FindingCard.jsx";
import { AuthProvider } from "../context/AuthContext.jsx";
import DashboardPage from "../pages/DashboardPage.jsx";

// Keep the real helpers (shortId, formatDate, ApiError ...) and replace only the network calls.
vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  const calls = ["me", "dashboard", "notifications", "classrooms"];
  return { ...real, api: Object.fromEntries(calls.map((k) => [k, vi.fn()])) };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  sessionStorage.clear();
  localStorage.clear();
});

function inRouter(ui) {
  return render(<MemoryRouter>{ui}</MemoryRouter>);
}

// ---------- findings ----------

const finding = {
  id: "f-1",
  summary: "Grammar: growth area in S3.",
  support_level: "developing",
  support_level_label: "Developing",
  confidence: 0.97,
  confidence_label: "High",
  pattern: "consistent",
  skill_state: "misapplied",
  standard_code: "3.L.1.A.d",
  strand: "Language",
  concept: "Grammar",
  standard_description: "Apply standard English grammar",
  evidence: [{ paragraph: 3, reason: "Combines most with a superlative." }],
  is_draft: true,
  teacher_response: null,
};

describe("FindingCard (read-only)", () => {
  it("shows level and confidence as words, never a percentage", () => {
    inRouter(<FindingCard finding={finding} />);
    expect(screen.getByText("Developing")).toBeInTheDocument();
    expect(screen.getByText("High confidence")).toBeInTheDocument();
    expect(screen.queryByText(/%/)).not.toBeInTheDocument();
    expect(screen.getByText("Happens throughout the essay")).toBeInTheDocument();
    expect(screen.getByText("Skill used, but not correctly")).toBeInTheDocument();
    expect(screen.getByText("Combines most with a superlative.")).toBeInTheDocument();
  });

  it("has no agree / disagree / dismiss controls in this release", () => {
    inRouter(<FindingCard finding={finding} />);
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Save answer/ })).not.toBeInTheDocument();
  });

  it("shows the standard on request", async () => {
    const user = userEvent.setup();
    inRouter(<FindingCard finding={finding} />);
    await user.click(screen.getByRole("button", { name: "What does this standard say?" }));
    expect(screen.getByText("Apply standard English grammar")).toBeInTheDocument();
  });
});

// ---------- dashboard ----------

describe("DashboardPage", () => {
  it("shows totals, class cards and what needs attention", async () => {
    api.me.mockResolvedValue({ id: 1, email: "t@x", role: "teacher", display_name: "Demo Teacher" });
    api.dashboard.mockResolvedValue({
      user: { display_name: "Demo Teacher", role: "teacher" },
      totals: { classrooms: 1, students: 18, students_needing_attention: 4, pending_pairs: 20, failed_reviews: 0 },
      classrooms: [
        {
          classroom_id: "c1",
          name: "English 9, Period 1",
          grade_level: 9,
          student_count: 18,
          students_needing_attention: 4,
          pending_pairs: 20,
          failed_reviews: 0,
          last_reviewed_at: "2026-11-12T13:23:34-06:00",
          analysis_as_of: null,
        },
      ],
    });
    api.notifications.mockResolvedValue([
      { id: "needs_attention:c1", kind: "needs_attention", classroom_id: "c1", count: 4, message: "4 students need attention in English 9, Period 1." },
    ]);

    render(
      <MemoryRouter>
        <AuthProvider>
          <DashboardPage />
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Welcome, Demo Teacher")).toBeInTheDocument();
    expect(screen.getByText("English 9, Period 1")).toBeInTheDocument();
    expect(await screen.findByText("4 students need attention in English 9, Period 1.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/classrooms/c1");
    expect(screen.getByText(/See who needs help \(4 students\)/)).toBeInTheDocument();
    // Peer pairs are left out of this release
    expect(screen.queryByText(/Pairs to decide|Peer pairs/)).not.toBeInTheDocument();
  });

  it("shows the backend's error", async () => {
    api.dashboard.mockRejectedValue(new Error("the database is not reachable"));
    api.notifications.mockResolvedValue([]);
    render(
      <MemoryRouter>
        <AuthProvider>
          <DashboardPage />
        </AuthProvider>
      </MemoryRouter>
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("the database is not reachable");
  });
});

// Routes used by notification links
describe("notification links", () => {
  it("send failures to the students tab and the rest to the class summary", async () => {
    const { notificationTarget } = await import("../components/Layout.jsx");
    expect(notificationTarget({ kind: "failed_reviews", classroom_id: "c 1" })).toBe("/classrooms/c%201/students");
    expect(notificationTarget({ kind: "needs_attention", classroom_id: "c1" })).toBe("/classrooms/c1");
  });
});
// ---------- plain-English helpers ----------
import { studentSummary } from "../pages/StudentPage.jsx";
import { SkillName, gradeOf } from "../components/ui.jsx";

describe("plain-English helpers", () => {
  it("reads the grade from a standard code", () => {
    expect(gradeOf("9-10.W.3.A")).toBe("9–10");
    expect(gradeOf("3.L.1.A.e")).toBe("3");
    expect(gradeOf("W.3")).toBeNull();
  });

  it("shows a skill by name and grade level, with the code only in the tooltip", () => {
    render(<SkillName code="8.W.3.A" name="Revise and Edit" strand="Writing" />);
    expect(screen.getByText("Revise and Edit")).toBeInTheDocument();
    expect(screen.getByText("Grade 8 level")).toBeInTheDocument();
    expect(screen.queryByText("8.W.3.A")).not.toBeInTheDocument();
    expect(screen.getByTitle("Standard 8.W.3.A")).toBeInTheDocument();
  });

  it("sums a student up in one sentence, naming a skill once across grade levels", () => {
    const concepts = {
      summary: { needs_attention: 3, emerging: 36, secure: 1 },
      concepts: [
        { concept_code: "6.W.3.A", concept_name: "Revise and Edit", status: "needs_attention" },
        { concept_code: "9-10.W.3.A", concept_name: "Revise and Edit", status: "needs_attention" },
        { concept_code: "9-10.RL.1.B", concept_name: "Word Meanings", status: "needs_attention" },
        { concept_code: "9-10.W.2.A", concept_name: "Development", status: "emerging" },
      ],
    };
    expect(studentSummary(concepts)).toBe(
      "Needs help with Revise and Edit (grades 6 and 9–10) and Word Meanings (grade 9–10). " +
        "Getting there on 36 skills; has 1 skill down."
    );
  });

  it("says so when nothing needs help", () => {
    expect(studentSummary({ summary: { emerging: 2 }, concepts: [] })).toBe(
      "Isn't struggling with any skill right now. Getting there on 2 skills."
    );
  });
});

import { groupFindings } from "../pages/StudentPage.jsx";

describe("findings grouped by skill", () => {
  const f = (id, concept, code, support_level, condition) => ({ id, concept, standard_code: code, support_level, condition });

  it("puts the most serious skill first and counts each problem", () => {
    const groups = groupFindings([
      f(1, "Grammar", "3.L.1.A.e", "approaching", "compound subject"),
      f(2, "Grammar", "5.L.1.A.e", "approaching", "compound subject"),
      f(3, "Revise and Edit", "8.W.3.A", "beginning", "unclear opening"),
      f(4, "Grammar", "3.L.1.A.g", "developing", "intervening phrase"),
    ]);
    expect(groups.map((g) => [g.name, g.worst, g.grades, g.findings.length])).toEqual([
      ["Revise and Edit", "beginning", ["8"], 1],
      ["Grammar", "developing", ["3", "5"], 3],
    ]);
    expect(groups[1].problems).toEqual([
      { text: "compound subject", count: 2 },
      { text: "intervening phrase", count: 1 },
    ]);
  });
});

describe("FindingCard with a condition and a root cause", () => {
  it("leads with the problem and says where it may come from", () => {
    inRouter(
      <FindingCard
        finding={{
          ...finding,
          condition: "unclear opening",
          root_causes: [{ standard_code: "5.L.1.A.e", concept: "Grammar", strand: "Language",
                          condition: "intervening phrase", rationale: "Same skill at grade 5." }],
        }}
      />
    );
    expect(screen.getByRole("heading", { name: "Unclear opening" })).toBeInTheDocument();
    expect(screen.getByText("Where it may come from")).toBeInTheDocument();
    expect(screen.getByText("Grade 5 level")).toBeInTheDocument();
    expect(screen.getByText(/Same skill at grade 5/)).toBeInTheDocument();
  });
});

import HelpPage from "../pages/HelpPage.jsx";
import { DataSourceBanner } from "../components/ui.jsx";

describe("explaining the data to a newcomer", () => {
  it("labels practice data and test-model results, and says nothing for real AI reviews", () => {
    const { unmount } = inRouter(<DataSourceBanner source="demo" />);
    expect(screen.getByText("Practice data.")).toBeInTheDocument();
    expect(screen.getByText(/no AI read these essays/)).toBeInTheDocument();
    unmount();
    inRouter(<DataSourceBanner source="test_model" />);
    expect(screen.getByText("Test model.")).toBeInTheDocument();
    cleanup();
    const { container } = inRouter(<DataSourceBanner source="ai" />);
    expect(container.querySelector(".source-banner")).toBeNull();
  });

  it("has a help page that explains the dataset, the grade levels and every status", () => {
    inRouter(<HelpPage />);
    expect(screen.getByRole("heading", { name: "How SASS works" })).toBeInTheDocument();
    expect(screen.getByText(/All students and essays are made up/)).toBeInTheDocument();
    expect(screen.getByText(/Why does a grade 9 class show grade 3–8 skills\?/)).toBeInTheDocument();
    for (const word of ["Needs attention", "Emerging", "Secure", "Not enough work yet"]) {
      expect(screen.getByText(word)).toBeInTheDocument();
    }
  });
});

describe("the whole standard on a finding", () => {
  it("shows the specific skill and the full standard text, not just the stem", async () => {
    const user = userEvent.setup();
    inRouter(
      <FindingCard
        finding={{
          ...finding,
          standard_code: "3.L.1.A.e",
          standard_description: "In speech and written form, apply standard English grammar to:",
          standard_detail: "use subject/verb agreement in sentences",
        }}
      />
    );
    expect(screen.getByText("Use subject/verb agreement in sentences")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "What does this standard say?" }));
    expect(
      screen.getByText(/apply standard English grammar to: use subject\/verb agreement in sentences/)
    ).toBeInTheDocument();
  });
});
