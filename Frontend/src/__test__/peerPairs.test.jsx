import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ApiError, api, saveSession } from "../api.js";
import { notificationTarget } from "../components/Layout.jsx";
import PeerPairsTab from "../pages/class/PeerPairsTab.jsx";
import PeerTutoringCard from "../components/PeerTutoringCard.jsx";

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
afterEach(() => {
  cleanup();
  sessionStorage.clear();
});

function renderTab() {
  return render(
    <MemoryRouter>
      <PeerPairsTab ctx={{ classroomId: "c1" }} />
    </MemoryRouter>
  );
}

const S = "/classrooms/c1/students";

describe("PeerPairsTab (the class's current pairs)", () => {
  it("lists approved pairs as the current tutoring, without decision buttons", async () => {
    api.peerPairs.mockResolvedValue({
      classroom_id: "c1",
      pending: 1,
      pairs: [
        pair(),
        pair({ pair_id: "p2", status: "approved", status_label: "Approved", decided_at: "2027-02-12T10:00:00Z",
               tutee: { student_id: "cccccccc3333", status_label: "Needs attention" } }),
      ],
    });
    renderTab();
    const table = await screen.findByRole("table", { name: "Current pairs" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(1);
    expect(within(rows[0]).getByText("aaaaaaaa")).toBeTruthy();
    expect(within(rows[0]).getByText("cccccccc")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /approve/i })).toBeNull();
  });

  it("lists the students with suggestions waiting, linking to their page", async () => {
    api.peerPairs.mockResolvedValue({
      classroom_id: "c1",
      pending: 2,
      pairs: [pair(), pair({ pair_id: "p3", tutor: { student_id: "dddddddd4444", status_label: "Secure" } }),
              pair({ pair_id: "p4", status: "rejected", status_label: "Rejected" })],
    });
    renderTab();
    const waiting = await screen.findByRole("region", { name: /Waiting for your decision/ });
    const link = within(waiting).getByRole("link", { name: "bbbbbbbb" });
    expect(link.getAttribute("href")).toBe(`${S}/bbbbbbbb2222/peer-tutoring`);
    expect(within(waiting).getByText(/2 possible tutors/)).toBeTruthy();
    expect(screen.getByText(/1 rejected suggestion/)).toBeTruthy();
    expect(screen.getByText(/No pairs approved yet/)).toBeTruthy();
  });

  it("lets the teacher end a current pair", async () => {
    saveSession({ token: "t", id: 1, email: "t@sass.test", name: "T", role: "teacher", teacher_id: "t1" });
    const approved = pair({ pair_id: "p2", status: "approved", status_label: "Approved" });
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 0, pairs: [approved] });
    api.decidePair.mockResolvedValue({ ...approved, status: "rejected", status_label: "Rejected" });
    renderTab();
    const table = await screen.findByRole("table", { name: "Current pairs" });
    await userEvent.click(within(table).getByRole("button", { name: /End pairing/ }));
    expect(api.decidePair).toHaveBeenCalledWith("p2", "rejected", "approved");
    expect(await screen.findByText(/No pairs approved yet/)).toBeTruthy();
  });

  it("shows an empty state when there are no pairs at all", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 0, pairs: [] });
    renderTab();
    expect(await screen.findByText(/No peer tutoring yet/)).toBeTruthy();
  });
});

function renderCard(studentId) {
  return render(
    <MemoryRouter>
      <PeerTutoringCard classroomId="c1" studentId={studentId} canDecide />
    </MemoryRouter>
  );
}

describe("PeerTutoringCard (one student)", () => {
  const PAIRS = [
    pair(), // aaaa would tutor bbbb (suggested)
    pair({ pair_id: "p2", status: "approved", status_label: "Approved", concept_name: "Grammar",
           tutee: { student_id: "cccccccc3333", status_label: "Needs attention" } }), // aaaa tutors cccc
    pair({ pair_id: "p5", status: "approved", status_label: "Approved", concept_name: "Development",
           tutor: { student_id: "eeeeeeee5555", status_label: "Secure" },
           tutee: { student_id: "aaaaaaaa1111", status_label: "Needs attention" } }), // eeee tutors aaaa
  ];

  it("shows who the student tutors and who tutors them", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 1, pairs: PAIRS });
    renderCard("aaaaaaaa1111");
    const tutoring = await screen.findByRole("list", { name: "Tutoring" });
    expect(within(tutoring).getByText("cccccccc")).toBeTruthy();
    expect(within(tutoring).getByText(/Grammar/)).toBeTruthy();
    const helped = screen.getByRole("list", { name: "Gets help from" });
    expect(within(helped).getByText("eeeeeeee")).toBeTruthy();
  });

  it("lists suggestions for the student with Approve and Reject", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 1, pairs: PAIRS });
    api.decidePair.mockResolvedValue(pair({ status: "approved", status_label: "Approved" }));
    renderCard("bbbbbbbb2222");
    const suggested = await screen.findByRole("table", { name: "Suggested pairs" });
    expect(within(suggested).getByText(/Could get help from/)).toBeTruthy();
    await userEvent.click(within(suggested).getByRole("button", { name: /approve/i }));
    expect(api.decidePair).toHaveBeenCalledWith("p1", "approved");
    const helped = await screen.findByRole("list", { name: "Gets help from" });
    expect(within(helped).getByText("aaaaaaaa")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "Suggested pairs" })).toBeNull();
  });

  it("ends an approved pair", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 1, pairs: PAIRS });
    api.decidePair.mockResolvedValue({ ...PAIRS[1], status: "rejected", status_label: "Rejected" });
    renderCard("aaaaaaaa1111");
    const tutoring = await screen.findByRole("list", { name: "Tutoring" });
    await userEvent.click(within(tutoring).getByRole("button", { name: /End pairing/ }));
    expect(api.decidePair).toHaveBeenCalledWith("p2", "rejected", "approved");
    expect(screen.queryByRole("list", { name: "Tutoring" })).toBeNull();
    expect(screen.getByText(/1 turned down or ended/)).toBeTruthy();
  });

  it("puts a turned-down pair back in the suggestions", async () => {
    const rejected = pair({ pair_id: "p9", status: "rejected", status_label: "Rejected", decided_at: "2027-02-01T00:00:00Z" });
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 0, pairs: [rejected] });
    api.decidePair.mockResolvedValue(pair({ pair_id: "p9" }));
    renderCard("bbbbbbbb2222");
    await userEvent.click(await screen.findByText(/1 turned down or ended/));
    await userEvent.click(screen.getByRole("button", { name: /Undo/ }));
    expect(api.decidePair).toHaveBeenCalledWith("p9", "suggested", "rejected");
    expect(await screen.findByRole("table", { name: "Suggested pairs" })).toBeTruthy();
  });

  it("shows the backend's message and reloads on 409", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 1, pairs: PAIRS });
    api.decidePair.mockRejectedValue(new ApiError("this pair was already approved", 409));
    renderCard("bbbbbbbb2222");
    await userEvent.click(await screen.findByRole("button", { name: /reject/i }));
    expect(await screen.findByText(/already approved/)).toBeTruthy();
    expect(api.peerPairs).toHaveBeenCalledTimes(2);
  });

  it("says so when the student has no pairs", async () => {
    api.peerPairs.mockResolvedValue({ classroom_id: "c1", pending: 1, pairs: PAIRS });
    renderCard("zzzzzzzz9999");
    expect(await screen.findByText(/No peer tutoring for this student yet/)).toBeTruthy();
  });
});

describe("pending pair notifications", () => {
  it("open the class's peer tutoring tab", () => {
    expect(notificationTarget({ kind: "pending_pairs", classroom_id: "c1" })).toBe("/classrooms/c1/pairs");
  });
});
