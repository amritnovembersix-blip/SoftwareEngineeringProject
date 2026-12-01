// the standards reference page.
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "../api.js";
import { SkillName } from "../components/ui.jsx";
import StandardsPage from "../pages/StandardsPage.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { standards: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const ROW = { code: "9-10.W.3.A.a", grade: "9 to 10", grade_min: 9, grade_max: 10, strand_code: "W", strand: "Writing",
              concept: "Revise and Edit", description: "Develop and strengthen writing by revising.",
              sub_expectation: "Revise for clarity.", reviewable: true };

function renderAt(url) {
  api.standards.mockResolvedValue({ total: 1, standards: [ROW] });
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/standards" element={<StandardsPage />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("StandardsPage", () => {
  it("reads ?q= on load and shows code, text and the reviewed badge", async () => {
    renderAt("/standards?q=9-10.W.3.A");
    expect(await screen.findByText("9-10.W.3.A.a")).toBeTruthy();
    expect(api.standards).toHaveBeenCalledWith(expect.objectContaining({ q: "9-10.W.3.A" }));
    expect(screen.getByText(/Develop and strengthen writing/)).toBeTruthy();
    expect(screen.getByText("Reviewed by SASS", { selector: ".pill" })).toBeTruthy();
    expect(screen.getByLabelText(/search/i).value).toBe("9-10.W.3.A");
  });

  it("filters update the request", async () => {
    renderAt("/standards");
    await screen.findByText("9-10.W.3.A.a");
    await userEvent.selectOptions(screen.getByLabelText(/grade/i), "9");
    await userEvent.selectOptions(screen.getByLabelText(/strand/i), "W");
    await waitFor(() =>
      expect(api.standards).toHaveBeenLastCalledWith(expect.objectContaining({ grade: "9", strand: "W" }))
    );
  });

  it("keeps a filter changed right after typing a search", async () => {
    renderAt("/standards");
    await screen.findByText("9-10.W.3.A.a");
    await userEvent.type(screen.getByLabelText(/search/i), "rev");
    await userEvent.selectOptions(screen.getByLabelText(/grade/i), "9"); // inside the search's 250 ms pause
    await waitFor(() =>
      expect(api.standards).toHaveBeenLastCalledWith(expect.objectContaining({ q: "rev", grade: "9" }))
    );
    await new Promise((r) => setTimeout(r, 400)); // let any late search update land
    expect(api.standards).toHaveBeenLastCalledWith(expect.objectContaining({ q: "rev", grade: "9" }));
  });
});

describe("SkillName", () => {
  it("links the code to the standards page when showCode is set", () => {
    render(
      <MemoryRouter>
        <SkillName code="9-10.W.3.A" name="Revise and Edit" showCode />
      </MemoryRouter>
    );
    expect(screen.getByRole("link", { name: "9-10.W.3.A" }).getAttribute("href")).toBe("/standards?q=9-10.W.3.A");
  });
});
