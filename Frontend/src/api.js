/**
 * SASS - every call the frontend makes to the backend.
 *
 * The frontend talks only to the FastAPI backend (Backend/, port 8001), never to the
 * agentic service, so the service token stays out of the browser.
 *
 * Only endpoints that exist in the backend (Amrit's branch backend/cleanup) are called here.
 * What the frontend still needs from the backend is listed in docs/BACKEND_GAPS.md.
 */

export const API_URL = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8001"
).replace(/\/$/, "");

// ------------------------------------
// Login session (token + user) in browser storage
// ------------------------------------

const TOKEN_KEY = "sassToken";
const USER_KEY = "sassUser";

function safeStorage(kind) {
  try {
    return kind === "local" ? window.localStorage : window.sessionStorage;
  } catch {
    return null;
  }
}

export function getToken() {
  return (
    safeStorage("session")?.getItem(TOKEN_KEY) ||
    safeStorage("local")?.getItem(TOKEN_KEY) ||
    null
  );
}

export function getUser() {
  const raw =
    safeStorage("session")?.getItem(USER_KEY) ||
    safeStorage("local")?.getItem(USER_KEY);
  try {
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

/** session = { token, name, role, email, id, teacher_id } (what api.login returns). */
export function saveSession(session, remember = false) {
  const { token, ...user } = session || {};
  if (!token) {
    throw new Error("Authentication token was not returned by the backend.");
  }
  clearSession();
  const storage = safeStorage(remember ? "local" : "session");
  storage?.setItem(TOKEN_KEY, token);
  storage?.setItem(USER_KEY, JSON.stringify(user));
}

/** Update the stored user (after GET /auth/me) without touching the token. */
export function updateStoredUser(user) {
  for (const kind of ["session", "local"]) {
    const s = safeStorage(kind);
    if (s?.getItem(TOKEN_KEY)) s.setItem(USER_KEY, JSON.stringify(user));
  }
}

export function clearSession() {
  for (const kind of ["session", "local"]) {
    safeStorage(kind)?.removeItem(TOKEN_KEY);
    safeStorage(kind)?.removeItem(USER_KEY);
  }
}

/** The backend's user object -> what the app stores. */
export function toSessionUser(u) {
  return {
    id: u?.id,
    email: u?.email,
    name: u?.display_name,
    role: (u?.role || "").toLowerCase(),
    teacher_id: u?.teacher_id ?? null,
    student_id: u?.student_id ?? null, // student accounts
  };
}

// ------------------------------------
// Request helper
// ------------------------------------

/** An error from the backend that keeps its HTTP status (404, 409, 422 ...). */
export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function detailText(detail) {
  if (!detail) return null;
  if (typeof detail === "string") return detail;
  // FastAPI validation errors: [{loc, msg}, ...]
  if (Array.isArray(detail)) return detail.map((d) => d.msg || String(d)).join("; ");
  if (typeof detail === "object") return detail.message || JSON.stringify(detail);
  return String(detail);
}

async function request(method, path, { body, auth = true } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = getToken();
  if (auth && token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(`Can't reach the backend at ${API_URL}. Is it running?`, 0);
  }

  // Expired or invalid login: back to the login page.
  if (response.status === 401 && auth) {
    clearSession();
    if (window.location.pathname !== "/login") window.location.assign("/login");
    throw new ApiError("Your session has ended. Please sign in again.", 401);
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const fallback =
      response.status === 429
        ? "The AI service is busy right now; try again in a minute."
        : `The backend returned ${response.status}.`;
    throw new ApiError(detailText(data && data.detail) || fallback, response.status);
  }
  return data;
}

const enc = encodeURIComponent;
/** One server-sent event block ("event: x\ndata: {...}") -> { event, data }; null when it has no data. */
export function parseEvent(block) {
  let event = "message";
  const data = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
  }
  if (!data.length) return null;
  const raw = data.join("\n");
  try {
    return { event, data: JSON.parse(raw) };
  } catch {
    return { event, data: raw };
  }
}

/**
 * POST whose answer streams back as server-sent events (the class analyst).
 * Calls onEvent(name, data) for each event as it arrives; resolves when the stream ends.
 */
async function streamEvents(path, body, onEvent) {
  const headers = { "Content-Type": "application/json", Accept: "text/event-stream" };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_URL}${path}`, { method: "POST", headers, body: JSON.stringify(body) });
  } catch {
    throw new ApiError(`Can't reach the backend at ${API_URL}. Is it running?`, 0);
  }
  if (response.status === 401) {
    clearSession();
    if (window.location.pathname !== "/login") window.location.assign("/login");
    throw new ApiError("Your session has ended. Please sign in again.", 401);
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new ApiError(detailText(data && data.detail) || `The backend returned ${response.status}.`, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (value) buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const ev = parseEvent(buffer.slice(0, cut));
      buffer = buffer.slice(cut + 2);
      if (ev) onEvent(ev.event, ev.data);
    }
    if (done) break;
  }
}

function qs(params) {
  const parts = Object.entries(params || {})
    .filter(([, v]) => v !== undefined && v !== null && v !== "")
    .map(([k, v]) => `${enc(k)}=${enc(v)}`);
  return parts.length ? `?${parts.join("&")}` : "";
}

// ------------------------------------
// Endpoints (Amrit's backend, branch backend/cleanup)
// ------------------------------------

export const api = {
  // Login
  login: async (email, password) => {
    const data = await request("POST", "/auth/login", {
      body: { email, password },
      auth: false,
    });
    return { token: data.access_token, ...toSessionUser(data.user) };
  },
  me: () => request("GET", "/auth/me"),

  // Home
  dashboard: () => request("GET", "/dashboard"),
  notifications: () => request("GET", "/notifications").then((rows) => rows || []),

  // Classrooms
  classrooms: () => request("GET", "/classrooms"),
  students: (classroomId) => request("GET", `/classrooms/${enc(classroomId)}/students`),
  conceptWeeks: (classroomId, strand) =>
    request("GET", `/classrooms/${enc(classroomId)}/concept-weeks${qs({ strand })}`),
  comparison: (a, b) => request("GET", `/comparison${qs({ classrooms: `${a},${b}` })}`),

  // One student
  concepts: (studentId, classroomId) =>
    request("GET", `/students/${enc(studentId)}/concepts${qs({ classroom_id: classroomId })}`),
  conceptHistory: (studentId, { classroomId, conceptCode } = {}) =>
    request(
      "GET",
      `/students/${enc(studentId)}/concept-history${qs({ classroom_id: classroomId, concept_code: conceptCode })}`
    ),
  // { classroomId }: only that class's work
  findings: (studentId, assignmentId, { classroomId } = {}) =>
    request("GET", `/students/${enc(studentId)}/findings${qs({ assignment_id: assignmentId, classroom_id: classroomId })}`),
  strengths: (studentId, assignmentId, { classroomId } = {}) =>
    request("GET", `/students/${enc(studentId)}/strengths${qs({ assignment_id: assignmentId, classroom_id: classroomId })}`),
  assignments: (classroomId) => request("GET", `/classrooms/${enc(classroomId)}/assignments`),
  respondToFinding: (findingId, body) => request("POST", `/findings/${enc(findingId)}/responses`, { body }),
  assignmentSummary: (classroomId, assignmentId) =>
    request("GET", `/classrooms/${enc(classroomId)}/assignments/${enc(assignmentId)}/summary`),

  // Peer tutoring (FR7)
  peerPairs: (classroomId) => request("GET", `/classrooms/${enc(classroomId)}/peer-pairs`),
  // `from`: the status the teacher saw, to end an approved pair or undo a decision
  decidePair: (pairId, status, from) =>
    request("PATCH", `/peer-pairs/${enc(pairId)}`, { body: from ? { status, from } : { status } }),

  // Meetings (FR6 teacher side)
  meetings: (classroomId) => request("GET", `/classrooms/${enc(classroomId)}/meetings`),
  studentMeetings: (studentId) => request("GET", `/students/${enc(studentId)}/meetings`),
  scheduleMeeting: (body) => request("POST", "/meetings", { body }),
  cancelMeeting: (id) => request("PATCH", `/meetings/${enc(id)}`, { body: { status: "cancelled" } }),

  // Principal
  principalOverview: () => request("GET", "/principal/overview"),
  reviewQuality: (classroomId) => request("GET", `/principal/review-quality${qs({ classroom_id: classroomId })}`),
  gradeClasses: (grade, subject = "ela") => request("GET", `/grade-levels/${enc(grade)}/classes${qs({ subject })}`),

  // Standards reference
  standards: ({ grade, strand, q, reviewable, limit } = {}) =>
    request("GET", `/standards${qs({ grade, strand, q, reviewable, limit })}`),

  // Review class
  startReview: (classroomId) => request("POST", `/classrooms/${enc(classroomId)}/reviews`),
  reviewProgress: (runId) => request("GET", `/reviews/${enc(runId)}`),

  // AI summaries, teacher side (backend PRs #51, #52)
  assignmentSummaries: (studentId, { classroomId, assignmentId } = {}) =>
    request(
      "GET",
      `/students/${enc(studentId)}/assignment-summaries${qs({ classroom_id: classroomId, assignment_id: assignmentId })}`
    ),
  studentOverview: (studentId, { classroomId } = {}) =>
    request("GET", `/students/${enc(studentId)}/overview${qs({ classroom_id: classroomId })}`),
  // forStudent: an instruction that shapes the student's own summary
  commentOnSummary: (summaryId, text, forStudent = false) =>
    request("POST", `/assignment-summaries/${enc(summaryId)}/comments`, { body: { text, for_student: forStudent } }),
  commentOnOverview: (overviewId, text, forStudent = false) =>
    request("POST", `/student-overviews/${enc(overviewId)}/comments`, { body: { text, for_student: forStudent } }),

  // AI summaries, student side (backend PR #53): released summaries only
  mySummaries: (studentId) => request("GET", `/students/${enc(studentId)}/student-summaries`),
  replyToSummary: (summaryId, text) =>
    request("POST", `/student-summaries/${enc(summaryId)}/comments`, { body: { text } }),

  // Class analyst (backend PRs #54, #55): one conversation per teacher and class
  analystThread: (classroomId) => request("GET", `/classrooms/${enc(classroomId)}/analyst/thread`),
  startClassReport: (classroomId, assignmentId) =>
    request("POST", `/classrooms/${enc(classroomId)}/analyst/reports`, { body: { assignment_id: assignmentId } }),
  // replies stream back: onEvent("text" | "tool" | "confirm" | "step" | "error" | "done", data)
  analystSend: (classroomId, text, onEvent) =>
    streamEvents(`/classrooms/${enc(classroomId)}/analyst/messages`, { text }, onEvent),
  // answer: { decision: "approve" } | { decision: "edit", args } | { decision: "reject", message? }
  analystAnswer: (classroomId, confirmationId, answer, onEvent) =>
    streamEvents(`/classrooms/${enc(classroomId)}/analyst/confirmations/${enc(confirmationId)}`, answer, onEvent),

  // Class reports (backend PR #55)
  classReports: (classroomId) => request("GET", `/classrooms/${enc(classroomId)}/reports`),
  classReport: (classroomId, reportId) =>
    request("GET", `/classrooms/${enc(classroomId)}/reports/${enc(reportId)}`),
};

// ------------------------------------
// Small display helpers
// ------------------------------------

/** Student IDs are long anonymous hashes; the first 8 characters are enough to tell them apart. */
export const shortId = (id) => (id || "").slice(0, 8);

export function formatDate(value, { withTime = false } = {}) {
  if (!value) return "—";
  // A bare date ("2027-01-11") is a calendar day: don't shift it by the time zone.
  const d = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T12:00:00`) : new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    ...(withTime ? { hour: "numeric", minute: "2-digit" } : {}),
  });
}

/** "Jan 11" for week columns. */
export function formatWeek(value) {
  if (!value) return "";
  const d = new Date(`${value}T12:00:00`);
  return Number.isNaN(d.getTime())
    ? value
    : d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;