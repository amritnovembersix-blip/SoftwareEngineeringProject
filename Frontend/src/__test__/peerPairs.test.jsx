import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ApiError, api } from "../api.js";
import { notificationTarget } from "../components/Layout.jsx";
import PeerPairsTab from "../pages/class/PeerPairsTab.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { peerPairs: vi.fn(), decidePair: vi.fn() } };
});

const pair = (over) => ({
  pair_id: "p1",
  classroom_id: "c1",
  concept_code: "9-10.W.3.A",
  skill_code: "9-10.W.3.A",
  strand: "Writing",
  concept_name: "Revise and Edit",
  tutor: { student_id: "aaaaaaaa1111", status: "secure", status_label: "Secure" },
  tutee: { student_id: "bbbbbbbb2222", status: "needs_attention", status_label: "Needs attention" },
  status: "suggested",
  status_label: "Suggested",
  decided_by: null,
  decided_at: null,
  ...over,
});

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

function renderTab() {
  return render(
    <MemoryRouter>
      <PeerPairsTab ctx={{ classroomId: "c1" }} />
    </MemoryRouter>
  );
}

describe("PeerPairsTab", () => {
  it("lists suggested pairs first with Approve and Reject", async () => {
    api.peerPairs.mockResolvedValue({
      classroom_id: "c1",
      pending: 1,
      pairs: [
        pair(),
        pair({ pair_id: "p2", status: "approved", status_label: "Approved", tutee: { student_id: "cccccccc3333", status_label: "Needs attention" } }),
      ],
    });
    renderTab();
    const rows = await screen.findAllByRole("row");
    const body = rows.slice(1);
    expect(body).toHaveLength(2);
    expect(within(body[0]).getByText("aaaaaaaa")).toBeTruthy();
    expect(within(body[0]).getByText("bbbbbbbb")).toBeTruthy();
    expect(within(body[0]).getByRole("button", { name: /approve/i })).toBeTruthy();
    expect(within(body[0]).getByRole("button", { name: /reject/i })).toBeTruthy();
    expect(within(body[1]).queryByRole("button", { name: /approve/i })).toBeNull();
    expect(within(body[1]).getByText("Approved")).toBeTruthy();
  });

  it("approve calls decidePair and shows the new status", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 1, pairs: [pair()] });
    api.decidePair.mockResolvedValue(pair({ status: "approved", status_label: "Approved", decided_by: "t@sass.test" }));
    renderTab();
    await userEvent.click(await screen.findByRole("button", { name: /approve/i }));
    expect(api.decidePair).toHaveBeenCalledWith("p1", "approved");
    expect(await screen.findByText("Approved")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /approve/i })).toBeNull();
  });

  it("shows the backend's message and reloads on 409", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 1, pairs: [pair()] });
    api.decidePair.mockRejectedValue(new ApiError("this pair was already approved", 409));
    renderTab();
    await userEvent.click(await screen.findByRole("button", { name: /reject/i }));
    expect(await screen.findByText(/already approved/)).toBeTruthy();
    expect(api.peerPairs).toHaveBeenCalledTimes(2);
  });

  it("shows an empty state when there are no suggestions", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 0, pairs: [] });
    renderTab();
    expect(await screen.findByText(/No peer tutoring suggestions yet/)).toBeTruthy();
  });
});

describe("pending pair notifications", () => {
  it("open the class's peer tutoring tab", () => {
    expect(notificationTarget({ kind: "pending_pairs", classroom_id: "c1" })).toBe("/classrooms/c1/pairs");
  });
});
