import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api.js";
import AnalystTab from "../pages/class/AnalystTab.jsx";
import ReportsTab from "../pages/class/ReportsTab.jsx";

// Replace the backend calls with fakes; keep the real getUser (it reads the stored session)
vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return {
    ...real,
    api: {
      analystThread: vi.fn(),
      assignments: vi.fn(),
      startClassReport: vi.fn(),
      analystSend: vi.fn(),
      analystAnswer: vi.fn(),
      classReports: vi.fn(),
      classReport: vi.fn(),
    },
  };
});

const signIn = (role) =>
  sessionStorage.setItem("sassUser", JSON.stringify({ id: 1, name: "T", role, teacher_id: "t1", student_id: null }));

beforeEach(() => {
  sessionStorage.setItem("sassToken", "fake");
  signIn("teacher");
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  sessionStorage.clear();
});

const STEPS = [
  { id: "flagged", title: "Flagged students", status: "done" },
  { id: "overviews", title: "Overviews", status: "pending" },
];
const CONFIRM = {
  id: "c1",
  tool: "save_teacher_comment",
  count: 1,
  args: { target_type: "assignment_summary", target_id: "ts2", text: "Add one fact per reason." },
};
const ctx = { classroomId: "c1" };

// A fake streamed reply: calls onEvent for each event, like the real stream reader
const streams = (events) => async (_cid, _x, onEvent) => {
  for (const [name, data] of events) onEvent(name, data);
};
const streamsAnswer = (events) => async (_cid, _id, _answer, onEvent) => {
  for (const [name, data] of events) onEvent(name, data);
};

function openThread(extra = {}) {
  api.analystThread.mockResolvedValue({
    messages: [{ role: "analyst", text: "I've read the Persuasive letter reviews." }],
    report: { id: "r1", assignment_id: "a2", steps: STEPS },
    pending_confirmation: null,
    ...extra,
  });
  api.assignments.mockResolvedValue({ assignments: [{ assignment_id: "a2", title: "Persuasive letter", reviewed: 8 }] });
  render(<AnalystTab ctx={ctx} />);
}

describe("Class review (analyst chat)", () => {
  it("is for the class's teacher only", () => {
    signIn("admin");
    render(<AnalystTab ctx={ctx} />);
    expect(screen.getByText("Teachers only")).toBeInTheDocument();
    expect(api.analystThread).not.toHaveBeenCalled();
  });

  it("shows the conversation and the review's steps", async () => {
    openThread();
    expect(await screen.findByText("I've read the Persuasive letter reviews.")).toBeInTheDocument();
    const steps = screen.getByRole("list", { name: "Review steps" });
    expect(within(steps).getByText("Overviews").closest("li")).toHaveAttribute("aria-current", "step");
  });

  it("starts a review for the chosen assignment when none is open", async () => {
    api.analystThread
      .mockResolvedValueOnce({ messages: [], report: null, pending_confirmation: null })
      .mockResolvedValueOnce({ messages: [], report: { id: "r1", assignment_id: "a2", steps: STEPS }, pending_confirmation: null });
    api.assignments.mockResolvedValue({ assignments: [{ assignment_id: "a2", title: "Persuasive letter", reviewed: 8 }] });
    api.startClassReport.mockResolvedValue({ report_id: "r1" });
    render(<AnalystTab ctx={ctx} />);
    await userEvent.click(await screen.findByRole("button", { name: "Start class review" }));
    expect(api.startClassReport).toHaveBeenCalledWith("c1", "a2");
    expect(await screen.findByRole("list", { name: "Review steps" })).toBeInTheDocument();
  });

  it("sends a message, shows the streamed reply, the activity and the approval card", async () => {
    api.analystSend.mockImplementation(
      streams([
        ["tool", { name: "get_findings" }],
        ["text", { delta: "Here's a comment " }],
        ["text", { delta: "for s1." }],
        ["confirm", CONFIRM],
        ["done", {}],
      ])
    );
    openThread();
    await userEvent.type(await screen.findByLabelText("Message to the analyst"), "Draft a comment for s1.");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(api.analystSend).toHaveBeenCalledWith("c1", "Draft a comment for s1.", expect.any(Function));
    expect(screen.getByText("Draft a comment for s1.")).toBeInTheDocument();
    expect(await screen.findByText("Here's a comment for s1.")).toBeInTheDocument();
    const card = screen.getByRole("group", { name: "The analyst wants to save a change" });
    expect(within(card).getByText("Save this comment?")).toBeInTheDocument();
    expect(within(card).getByText("Add one fact per reason.")).toBeInTheDocument();
    expect(within(card).queryByText("ts2")).not.toBeInTheDocument(); // ids stay hidden
  });

  it("approves a waiting change", async () => {
    api.analystAnswer.mockImplementation(streamsAnswer([["text", { delta: "Saved." }], ["done", {}]]));
    openThread({ pending_confirmation: CONFIRM });
    await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
    expect(api.analystAnswer).toHaveBeenCalledWith("c1", "c1", { decision: "approve" }, expect.any(Function));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "The analyst wants to save a change" })).not.toBeInTheDocument();
  });

  it("sends the teacher's edited text as args", async () => {
    api.analystAnswer.mockImplementation(streamsAnswer([["done", {}]]));
    openThread({ pending_confirmation: CONFIRM });
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const box = screen.getByRole("textbox", { name: "Text" });
    await userEvent.clear(box);
    await userEvent.type(box, "Two sources next time.");
    await userEvent.click(screen.getByRole("button", { name: "Save my version" }));
    expect(api.analystAnswer).toHaveBeenCalledWith(
      "c1",
      "c1",
      { decision: "edit", args: { ...CONFIRM.args, text: "Two sources next time." } },
      expect.any(Function)
    );
  });

  it("rejects with a reason", async () => {
    api.analystAnswer.mockImplementation(streamsAnswer([["done", {}]]));
    openThread({ pending_confirmation: CONFIRM });
    await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
    await userEvent.type(screen.getByRole("textbox", { name: /Why\?/ }), "Too harsh");
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));
    expect(api.analystAnswer).toHaveBeenCalledWith("c1", "c1", { decision: "reject", message: "Too harsh" }, expect.any(Function));
  });

  it("has no Edit for closing the review (nothing to edit)", async () => {
    openThread({ pending_confirmation: { id: "c2", tool: "close_report", count: 1, args: {} } });
    expect(await screen.findByText("Close the review and release the student summaries?")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("explains a busy analyst (409)", async () => {
    api.analystSend.mockRejectedValue(Object.assign(new Error("busy"), { status: 409 }));
    openThread();
    await userEvent.type(await screen.findByLabelText("Message to the analyst"), "Hi");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText(/still answering/)).toBeInTheDocument();
  });
});

describe("Reports tab", () => {
  const REPORTS = {
    reports: [
      {
        report_id: "r0", assignment_title: "Narrative", status: "closed", status_label: "Done",
        opened_at: "2027-01-22T15:00:00Z", closed_at: "2027-01-23T15:00:00Z", student_count: 2,
        students_pending: 0, question_count: 1, steps: STEPS,
      },
    ],
  };

  it("lists reviews and opens one", async () => {
    api.classReports.mockResolvedValue(REPORTS);
    api.classReport.mockResolvedValue({
      ...REPORTS.reports[0],
      students: [{ student_id: "s7", list: "flagged", status: "skipped", note: "absent" }],
      questions: [
        { question_id: "q1", student_id: "s4", question: "Was this rushed?", status: "answered", answer: "Yes, sick." },
      ],
    });
    render(<ReportsTab ctx={ctx} />);
    expect(await screen.findByText("Done")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Narrative" }));
    expect(api.classReport).toHaveBeenCalledWith("c1", "r0");
    const detail = await screen.findByRole("region", { name: "Report for Narrative" });
    expect(within(detail).getByText("Skipped")).toBeInTheDocument();
    expect(within(detail).getByText("absent")).toBeInTheDocument();
    expect(within(detail).getByText("Was this rushed?")).toBeInTheDocument();
  });

  it("shows an empty state before any review", async () => {
    api.classReports.mockResolvedValue({ reports: [] });
    render(<ReportsTab ctx={ctx} />);
    expect(await screen.findByText("No class reviews yet")).toBeInTheDocument();
  });
});