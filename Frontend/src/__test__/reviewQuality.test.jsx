import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api.js";
import ReviewQualityPage, { quadrantOf } from "../pages/ReviewQualityPage.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { reviewQuality: vi.fn(), classrooms: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const level = (label, findings, agree, disagree, dismiss) => ({
  label, findings, answered: agree + disagree + dismiss, agree, disagree, dismiss,
});
const skill = (concept_name, avg_confidence, findings, agree, disagree, dismiss = 0) => ({
  concept_name, strand: "Writing", avg_confidence, findings, low: 0,
  answered: agree + disagree + dismiss, agree, disagree, dismiss,
});
const DATA = {
  findings: 300, answered: 120, simulated_answers: 120,
  stances: { agree: 80, disagree: 30, dismiss: 10 },
  confidence: [level("High", 250, 70, 20, 5), level("Medium", 30, 8, 6, 3), level("Low", 20, 2, 4, 2)],
  skills: [
    skill("Revise and Edit", 0.86, 60, 30, 5),
    skill("Grammar", 0.84, 40, 4, 10),
    skill("Development", 0.72, 20, 9, 1),
    skill("Draft", 0.7, 10, 1, 5),
    skill("Rare", 0.9, 3, 1, 0),
  ],
};

describe("quadrantOf", () => {
  it("places a skill by average confidence and teacher agreement", () => {
    expect(quadrantOf(DATA.skills[0])).toBe("trusted");
    expect(quadrantOf(DATA.skills[1])).toBe("overconfident");
    expect(quadrantOf(DATA.skills[2])).toBe("underconfident");
    expect(quadrantOf(DATA.skills[3])).toBe("unreliable");
    expect(quadrantOf(DATA.skills[4])).toBeNull(); // too few answers to say
  });
});

describe("ReviewQualityPage", () => {
  const show = () => {
    api.reviewQuality.mockResolvedValue(DATA);
    api.classrooms.mockResolvedValue([{ id: "c1", name: "English 9, Period 1" }]);
    return render(
      <MemoryRouter>
        <ReviewQualityPage />
      </MemoryRouter>
    );
  };

  it("leads with the totals and says when answers are simulated", async () => {
    show();
    expect(await screen.findByText("120 of 300")).toBeTruthy(); // findings answered
    expect(screen.getByText(/simulated/i)).toBeTruthy();
  });

  it("shows teacher agreement for each confidence level (calibration)", async () => {
    show();
    const chart = await screen.findByRole("img", { name: /High confidence: 70 agree, 20 disagree, 5 dismiss of 95 answered/ });
    expect(chart).toBeTruthy();
    expect(screen.getByRole("img", { name: /Low confidence: 2 agree/ })).toBeTruthy();
  });

  it("plots each skill in the trust quadrant and lists the overconfident ones", async () => {
    show();
    const quad = await screen.findByRole("img", { name: /Trust quadrant/ });
    expect(quad.querySelectorAll("circle")).toHaveLength(4); // "Rare" has too few answers
    const list = screen.getByRole("region", { name: /Overconfident/ });
    expect(within(list).getByText("Grammar")).toBeTruthy();
    expect(within(list).queryByText("Revise and Edit")).toBeNull();
  });
});
