import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api.js";
import AiSummaryTab from "../pages/AiSummaryTab.jsx";

// Replace the real backend calls with fakes we control
vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return {
    ...real,
    api: {
      assignmentSummaries: vi.fn(),
      studentOverview: vi.fn(),
      commentOnSummary: vi.fn(),
      commentOnOverview: vi.fn(),
      mySummaries: vi.fn(),
      replyToSummary: vi.fn(),
    },
  };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const summary = (id, audience, body, extra = {}) => ({
  summary_id: id,
  audience,
  body,
  citations: [],
  injection_suspected: false,
  released_at: null,
  prompt_version: "v1",
  model: "m",
  created_at: "2027-02-10T10:00:00Z",
  ai_written: true,
  ...extra,
});

// What GET /students/{id}/assignment-summaries returns
const ASSIGNMENTS = {
  student_id: "s1",
  assignments: [
    {
      assignment_id: "a1",
      assignment_title: "Persuasive letter",
      submission_type: "essay",
      classroom_id: "c1",
      due_at: "2027-02-09",
      attempt: 1,
      reviewed_at: "2027-02-10T09:00:00Z",
      teacher_summary: summary("ts1", "teacher", "Strong claim, weak evidence.", { injection_suspected: true }),
      student_summary: summary("ss1", "student", "Great claim! Add more evidence.", { released_at: "2027-02-11T00:00:00Z" }),
      student_summary_released: true,
      teacher_versions: 2,
      comments: [
        {
          comment_id: "k1", target_type: "assignment_summary", target_id: "ts1", author_role: "teacher",
          author_id: "t1", body: "Mention the counterargument.", for_student: true, via: "ui",
          created_at: "2027-02-10T12:00:00Z",
        },
      ],
    },
  ],
};

// What GET /students/{id}/overview returns
const OVERVIEWS = {
  student_id: "s1",
  overviews: [
    {
      classroom_id: "c1",
      classroom_name: "English 9",
      latest: {
        overview_id: "o2", body: "Improving on evidence.", citations: [], source: "auto", source_label: "Auto",
        mode: "full", based_on_id: "o1", report_id: null, created_at: "2027-02-12T00:00:00Z", ai_written: true,
      },
      history: [
        {
          overview_id: "o1", body: "Steady.", citations: [], source: "teacher_reviewed",
          source_label: "Reviewed by you", mode: "full", based_on_id: null, report_id: null,
          created_at: "2027-01-12T00:00:00Z", ai_written: true,
        },
      ],
      comments: [],
    },
  ],
};

// Render the teacher view with the fake data above
function teacherView(canComment = true) {
  api.assignmentSummaries.mockResolvedValue(ASSIGNMENTS);
  api.studentOverview.mockResolvedValue(OVERVIEWS);
  render(<AiSummaryTab studentId="s1" classroomId="c1" canComment={canComment} />);
}
describe("AI summary tab, teacher view", () => {
  it("loads this class's summaries and overview", async () => {
    teacherView();
    expect(await screen.findByText("Strong claim, weak evidence.")).toBeInTheDocument();
    expect(api.assignmentSummaries).toHaveBeenCalledWith("s1", { classroomId: "c1" });
    expect(api.studentOverview).toHaveBeenCalledWith("s1", { classroomId: "c1" });
    expect(screen.getByText("Great claim! Add more evidence.")).toBeInTheDocument();
    expect(screen.getByText("Released")).toBeInTheDocument();
    expect(screen.getByText("Improving on evidence.")).toBeInTheDocument();
    expect(screen.getByText("Auto")).toBeInTheDocument();
    expect(screen.getByText("Earlier versions (1)")).toBeInTheDocument();
    expect(screen.getByText("1 assignment summarized · 1 released")).toBeInTheDocument();
  });

  it("warns when the student's text may have steered the AI", async () => {
    teacherView();
    expect(await screen.findByText(/may have tried to steer the AI/)).toBeInTheDocument();
  });

  it("shows existing comments, with the For the student tag", async () => {
    teacherView();
    const card = await screen.findByRole("region", { name: "Summary for Persuasive letter" });
    expect(within(card).getByText("Mention the counterargument.")).toBeInTheDocument();
    expect(within(card).getByText("For the student")).toBeInTheDocument();
  });

  it("saves a comment on the teacher summary and adds it to the list", async () => {
    api.commentOnSummary.mockResolvedValue({
      comment_id: "k2", target_type: "assignment_summary", target_id: "ts1", author_role: "teacher",
      author_id: "t1", body: "Nice work.", for_student: false, via: "ui", created_at: "2027-02-13T00:00:00Z",
    });
    teacherView();
    const card = await screen.findByRole("region", { name: "Summary for Persuasive letter" });
    await userEvent.click(within(card).getByRole("button", { name: "Add comment" }));
    await userEvent.type(within(card).getByLabelText("Comment on this summary"), "  Nice work.  ");
    await userEvent.click(within(card).getByRole("button", { name: "Save" }));
    expect(api.commentOnSummary).toHaveBeenCalledWith("ts1", "Nice work.", false);
    expect(await within(card).findByText("Nice work.")).toBeInTheDocument();
  });

  it("sends For the student on an overview comment", async () => {
    api.commentOnOverview.mockResolvedValue({
      comment_id: "k3", target_type: "student_overview", target_id: "o2", author_role: "teacher",
      author_id: "t1", body: "Focus on evidence.", for_student: true, via: "ui", created_at: "2027-02-13T00:00:00Z",
    });
    teacherView();
    const card = await screen.findByRole("region", { name: "Overview for English 9" });
    await userEvent.click(within(card).getByRole("button", { name: "Add comment" }));
    await userEvent.type(within(card).getByLabelText("Comment on this overview"), "Focus on evidence.");
    await userEvent.click(within(card).getByRole("checkbox"));
    await userEvent.click(within(card).getByRole("button", { name: "Save" }));
    expect(api.commentOnOverview).toHaveBeenCalledWith("o2", "Focus on evidence.", true);
  });

  it("shows the backend's error when a comment fails", async () => {
    api.commentOnSummary.mockRejectedValue(new Error("only the class's teacher can comment on its summaries"));
    teacherView();
    const card = await screen.findByRole("region", { name: "Summary for Persuasive letter" });
    await userEvent.click(within(card).getByRole("button", { name: "Add comment" }));
    await userEvent.type(within(card).getByLabelText("Comment on this summary"), "Hi");
    await userEvent.click(within(card).getByRole("button", { name: "Save" }));
    expect(await within(card).findByText(/only the class's teacher/)).toBeInTheDocument();
  });

  it("hides the comment boxes when the user can't comment (principal)", async () => {
    teacherView(false);
    await screen.findByText("Strong claim, weak evidence.");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add comment" })).not.toBeInTheDocument();
    expect(screen.getAllByText("Teacher version").length).toBeGreaterThan(0);
    expect(screen.queryByText(/Your comments shape/)).not.toBeInTheDocument();
  });

  it("shows empty states when nothing has been written yet", async () => {
    api.assignmentSummaries.mockResolvedValue({ student_id: "s1", assignments: [] });
    api.studentOverview.mockResolvedValue({ student_id: "s1", overviews: [] });
    render(<AiSummaryTab studentId="s1" classroomId="c1" canComment />);
    expect(await screen.findByText("No overview yet")).toBeInTheDocument();
    expect(screen.getByText("No assignment summaries yet")).toBeInTheDocument();
  });
});

describe("AI summary tab, student view", () => {
  const MINE = {
    student_id: "s1",
    summaries: [
      {
        summary_id: "ss1", assignment_id: "a1", assignment_title: "Persuasive letter", submission_type: "essay",
        classroom_id: "c1", classroom_name: "English 9", body: "Great claim! Add more evidence.",
        released_at: "2027-02-11T00:00:00Z", ai_written: true, my_comments: [],
      },
    ],
  };

  it("shows only the student's released summaries, and never calls the teacher endpoints", async () => {
    api.mySummaries.mockResolvedValue(MINE);
    render(<AiSummaryTab studentId="s1" classroomId="c1" studentMode />);
    expect(await screen.findByText("Great claim! Add more evidence.")).toBeInTheDocument();
    expect(api.mySummaries).toHaveBeenCalledWith("s1");
    expect(api.assignmentSummaries).not.toHaveBeenCalled();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("sends a reply and shows the backend's thank-you", async () => {
    api.mySummaries.mockResolvedValue(MINE);
    api.replyToSummary.mockResolvedValue({
      comment_id: "r1", created_at: "2027-02-12T00:00:00Z", message: "Thank you, your teacher will see this.",
    });
    render(<AiSummaryTab studentId="s1" classroomId="c1" studentMode />);
    
    await userEvent.click(await screen.findByRole("button", { name: "Reply" }));
    await userEvent.type(screen.getByLabelText("Reply to your teacher"), "I'll add a source.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(api.replyToSummary).toHaveBeenCalledWith("ss1", "I'll add a source.");
    expect(await screen.findByText("Thank you, your teacher will see this.")).toBeInTheDocument();
    expect(screen.getByText("I'll add a source.")).toBeInTheDocument();
  });

  it("shows an empty state before anything is released", async () => {
    api.mySummaries.mockResolvedValue({ student_id: "s1", summaries: [] });
    render(<AiSummaryTab studentId="s1" studentMode />);
    expect(await screen.findByText("No summaries yet")).toBeInTheDocument();
  });
});