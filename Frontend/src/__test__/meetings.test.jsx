// meetings (FR6, teacher side).
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ApiError, api } from "../api.js";
import MeetingsCard from "../components/MeetingsCard.jsx";
import ScheduleMeeting from "../components/ScheduleMeeting.jsx";
import MeetingsTab from "../pages/class/MeetingsTab.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  const calls = ["meetings", "studentMeetings", "scheduleMeeting", "cancelMeeting"];
  return { ...real, api: Object.fromEntries(calls.map((k) => [k, vi.fn()])) };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const concepts = [
  { concept_code: "6.W.3.A", concept_name: "Revise and Edit", status: "emerging" },
  { concept_code: "9-10.W.3.A", concept_name: "Revise and Edit", status: "needs_attention" },
];

const meeting = (over) => ({
  meeting_id: "m1", classroom_id: "c1", student_id: "s1abcdef99", teacher_id: "t", concept_code: "9-10.W.3.A",
  skill_code: "W.3.A", concept_name: "Revise and Edit", starts_at: "2027-03-02T15:00:00Z", note: "Bring draft",
  status: "scheduled", status_label: "Scheduled", ...over,
});

describe("ScheduleMeeting", () => {
  it("defaults the skill to the first needs-attention skill and sends the meeting", async () => {
    api.scheduleMeeting.mockResolvedValue(meeting());
    const done = vi.fn();
    render(<ScheduleMeeting classroomId="c1" studentId="s1" concepts={concepts} onScheduled={done} />);
    expect(screen.getByLabelText(/skill/i).value).toBe("9-10.W.3.A");
    await userEvent.type(screen.getByLabelText(/when/i), "2027-03-02T09:00");
    await userEvent.type(screen.getByLabelText(/note/i), "Bring draft");
    await userEvent.click(screen.getByRole("button", { name: /schedule/i }));
    const body = api.scheduleMeeting.mock.calls[0][0];
    expect(body).toMatchObject({ classroom_id: "c1", student_id: "s1", concept_code: "9-10.W.3.A", note: "Bring draft" });
    expect(new Date(body.starts_at).toISOString()).toBe(body.starts_at);
    expect(done).toHaveBeenCalled();
  });

  it("shows the backend's message when the time is rejected", async () => {
    api.scheduleMeeting.mockRejectedValue(new ApiError("pick a time in the future", 422));
    render(<ScheduleMeeting classroomId="c1" studentId="s1" concepts={concepts} onScheduled={vi.fn()} />);
    await userEvent.type(screen.getByLabelText(/when/i), "2020-01-01T09:00");
    await userEvent.click(screen.getByRole("button", { name: /schedule/i }));
    expect(await screen.findByText(/pick a time in the future/)).toBeTruthy();
  });
});

describe("MeetingsTab", () => {
  it("lists the class's meetings with Cancel on scheduled ones", async () => {
    api.meetings.mockResolvedValue({ meetings: [meeting(), meeting({ meeting_id: "m2", status: "cancelled", status_label: "Cancelled" })] });
    api.cancelMeeting.mockResolvedValue(meeting({ status: "cancelled", status_label: "Cancelled" }));
    render(<MemoryRouter><MeetingsTab ctx={{ classroomId: "c1" }} /></MemoryRouter>);
    const rows = (await screen.findAllByRole("row")).slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText("s1abcdef")).toBeTruthy();
    expect(within(rows[1]).queryByRole("button", { name: /cancel/i })).toBeNull();
    await userEvent.click(within(rows[0]).getByRole("button", { name: /cancel/i }));
    expect(api.cancelMeeting).toHaveBeenCalledWith("m1");
    expect(await within(rows[0]).findByText("Cancelled")).toBeTruthy();
  });

  it("has an empty state", async () => {
    api.meetings.mockResolvedValue({ meetings: [] });
    render(<MemoryRouter><MeetingsTab ctx={{ classroomId: "c1" }} /></MemoryRouter>);
    expect(await screen.findByText(/No meetings yet/)).toBeTruthy();
  });
});

describe("MeetingsCard", () => {
  it("lets a teacher schedule and cancel", async () => {
    api.studentMeetings.mockResolvedValue({ meetings: [meeting()] });
    render(<MeetingsCard studentId="s1" classroomId="c1" concepts={concepts} canSchedule />);
    expect(await screen.findByText(/Bring draft/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /schedule meeting/i })).toBeTruthy();
    expect(screen.getByRole("button", { name: /cancel/i })).toBeTruthy();
  });

  it("is read-only for a student", async () => {
    api.studentMeetings.mockResolvedValue({ meetings: [meeting()] });
    render(<MeetingsCard studentId="s1" classroomId="c1" concepts={concepts} canSchedule={false} />);
    expect(await screen.findByText(/Bring draft/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /schedule meeting/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /cancel/i })).toBeNull();
  });
});
