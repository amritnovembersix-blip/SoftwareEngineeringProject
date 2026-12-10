import { useEffect, useRef, useState } from "react";
import { api, getUser } from "../../api.js";
import Markdown from "../../components/Markdown.jsx";
import { EmptyState, PageGuide, Status } from "../../components/ui.jsx";

/**
 * "Class review" tab: the teacher's chat with the class analyst (backend PRs #54, #55).
 * Pick an assignment to start a review; the analyst walks through the class step by step, and any
 * change it wants to save (comments, overviews, closing the report) waits for Approve / Edit / Reject.
 */

// What the analyst is doing, in plain words ("tool" events)
const TOOL_LABEL = {
  get_findings: "Reading findings…",
  get_assignment_summaries: "Reading assignment summaries…",
  get_student_overview: "Reading a student overview…",
  save_teacher_comment: "Preparing a comment…",
  record_finding_response: "Preparing your answer to a finding…",
  save_student_instructions: "Preparing instructions for the student summaries…",
  save_overviews: "Preparing overviews…",
  close_report: "Getting ready to close the review…",
};
const toolLabel = (name) => TOOL_LABEL[name] || `Working (${String(name).replace(/_/g, " ")})…`;

// What the analyst asks to save ("confirm" events)
const CONFIRM_TITLE = {
  save_teacher_comment: "Save this comment?",
  record_finding_response: "Record your answer to this finding?",
  save_student_instructions: "Save these instructions for the student summaries?",
  save_overviews: "Save these overviews?",
  close_report: "Close the review and release the student summaries?",
};

export default function AnalystTab({ ctx }) {
  const { classroomId } = ctx;
  const isTeacher = getUser()?.role === "teacher";
  const [thread, setThread] = useState(null);
  const [assignments, setAssignments] = useState(null);
  const [error, setError] = useState(null);

  const load = () =>
    Promise.all([api.analystThread(classroomId), api.assignments(classroomId)])
      .then(([t, a]) => {
        setThread(t);
        setAssignments(a?.assignments || []);
      })
      .catch(setError);

  useEffect(() => {
    if (!isTeacher) return;
    setThread(null);
    setError(null);
    load();
  }, [classroomId, isTeacher]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!isTeacher) {
    return <EmptyState title="Teachers only">Only the class's teacher can talk to the class analyst.</EmptyState>;
  }

  return (
    <Status loading={!thread && !error} error={error}>
      {thread && (
        <div className="stack">
          <PageGuide>
            The class analyst goes through one assignment with you, student by student. Ask it anything about the
            class. Nothing is saved until you approve it.
          </PageGuide>
          {!thread.report && <StartReview classroomId={classroomId} assignments={assignments} onStarted={load} />}
          <Chat key={thread.report?.id || "no-report"} classroomId={classroomId} thread={thread} />
        </div>
      )}
    </Status>
  );
}

/** No review open: pick an assignment and start one. */
function StartReview({ classroomId, assignments, onStarted }) {
  const reviewed = (assignments || []).filter((a) => a.reviewed > 0);
  const [assignmentId, setAssignmentId] = useState(reviewed[0]?.assignment_id || "");
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState(null);

  if (!reviewed.length) {
    return <p className="notice">No reviewed assignments yet. Run Review class on the Students tab first.</p>;
  }

  const start = async () => {
    setStarting(true);
    setError(null);
    try {
      await api.startClassReport(classroomId, assignmentId);
      await onStarted();
    } catch (e) {
      if (e.status === 409) await onStarted(); // a review is already open: just show it
      else setError(e.message);
    } finally {
      setStarting(false);
    }
  };

  return (
    <section className="card toolbar" aria-label="Start a class review">
      <label className="field-inline">
        Assignment
        <select aria-label="Assignment to review" value={assignmentId} onChange={(e) => setAssignmentId(e.target.value)}>
          {reviewed.map((a) => (
            <option key={a.assignment_id} value={a.assignment_id}>
              {a.title}
            </option>
          ))}
        </select>
      </label>
      <button type="button" className="btn btn-primary" disabled={starting || !assignmentId} onClick={start}>
        {starting ? "Starting…" : "Start class review"}
      </button>
      {error && <p className="error small">{error}</p>}
    </section>
  );
}

/** The open review's steps: done ✓, the current one highlighted, the rest waiting. */
export function Steps({ steps }) {
  if (!steps?.length) return null;
  const current = steps.findIndex((s) => s.status !== "done");
  return (
    <ol className="analyst-steps" aria-label="Review steps">
      {steps.map((s, i) => {
        const state = s.status === "done" ? "done" : i === current ? "current" : "waiting";
        return (
          <li key={s.id} className={`analyst-step ${state}`} aria-current={state === "current" ? "step" : undefined}>
            <span className="analyst-step-dot" aria-hidden="true">
              {state === "done" ? "✓" : i + 1}
            </span>
            {s.title}
          </li>
        );
      })}
    </ol>
  );
}

/** The conversation, the streaming reply, the approval card and the message box. */
function Chat({ classroomId, thread }) {
  const [messages, setMessages] = useState(thread.messages || []);
  const [steps, setSteps] = useState(thread.report?.steps || null);
  const [pending, setPending] = useState(thread.pending_confirmation);
  const [draft, setDraft] = useState(""); // the analyst's reply while it streams in
  const [activity, setActivity] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [text, setText] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "nearest" });
  }, [messages, draft, pending]);

  // Runs one streamed turn (a message or an answer to a confirmation) and collects its events.
  const run = async (call) => {
    setBusy(true);
    setError(null);
    setPending(null);
    let reply = "";
    try {
      await call((event, data) => {
        if (event === "text") {
          reply += data.delta || "";
          setDraft(reply);
          setActivity(null);
        } else if (event === "tool") setActivity(toolLabel(data.name));
        else if (event === "confirm") setPending(data);
        else if (event === "step") setSteps(data.steps);
        else if (event === "error") setError("The analyst stopped answering. Try again.");
      });
    } catch (e) {
      setError(e.status === 409 ? "The analyst is still answering. Wait a moment and try again." : e.message);
    } finally {
      if (reply) setMessages((prev) => [...prev, { role: "analyst", text: reply }]);
      setDraft("");
      setActivity(null);
      setBusy(false);
    }
  };

  const send = () => {
    const t = text.trim();
    if (!t || busy) return;
    setText("");
    setMessages((prev) => [...prev, { role: "teacher", text: t }]);
    run((onEvent) => api.analystSend(classroomId, t, onEvent));
  };

  const answer = (body) => run((onEvent) => api.analystAnswer(classroomId, pending.id, body, onEvent));

  return (
    <section className="card analyst-chat" aria-label="Chat with the class analyst">
      <Steps steps={steps} />
      <div className="analyst-messages" aria-live="polite">
        {messages.length === 0 && !draft && (
          <p className="muted small">Say hello, or ask something like "Who needs the most help on this essay?"</p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`analyst-msg ${m.role}`}>
            <span className="analyst-who">{m.role === "teacher" ? "You" : "Analyst"}</span>
            {m.role === "teacher" ? <p>{m.text}</p> : <Markdown text={m.text} />}
          </div>
        ))}
        {draft && (
          <div className="analyst-msg analyst">
            <span className="analyst-who">Analyst</span>
            <Markdown text={draft} />
          </div>
        )}
        {activity && <p className="analyst-activity small muted">{activity}</p>}
        {busy && !draft && !activity && <p className="analyst-activity small muted">Thinking…</p>}
        {pending && <ConfirmCard key={pending.id} pending={pending} busy={busy} onAnswer={answer} />}
        <div ref={endRef} />
      </div>

      {error && <p className="error small">{error}</p>}

      <div className="analyst-compose">
        <textarea
          rows={2}
          maxLength={8000}
          value={text}
          aria-label="Message to the analyst"
          placeholder={pending ? "Answer the card above first, or type a message" : "Ask the analyst…"}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
        />
        <button type="button" className="btn btn-primary" disabled={busy || !text.trim()} onClick={send}>
          Send
        </button>
      </div>
    </section>
  );
}

// Shown on the card; ids and target types are left out. Only text and reason can be edited.
const HIDDEN = (key) => key.endsWith("_id") || key === "target_type" || key === "replace" || key === "mode";
const EDITABLE = new Set(["text", "reason"]);
const FIELD_LABEL = { text: "Text", reason: "Reason", stance: "Your answer" };

/** The card's fields: top-level text values, and each item's text in a list (overviews). */
function cardFields(args) {
  const fields = [];
  for (const [key, value] of Object.entries(args || {})) {
    if (typeof value === "string" && !HIDDEN(key)) {
      fields.push({ key, label: FIELD_LABEL[key] || key.replace(/_/g, " "), editable: EDITABLE.has(key) });
    }
    if (Array.isArray(value)) {
      value.forEach((item, i) => {
        if (item && typeof item.text === "string") {
          fields.push({ key, index: i, label: item.student_id ? `Student ${item.student_id}` : `Item ${i + 1}`, editable: true });
        }
      });
    }
  }
  return fields;
}

const fieldValue = (args, f) => (f.index === undefined ? args[f.key] : args[f.key][f.index].text);

function withField(args, f, value) {
  if (f.index === undefined) return { ...args, [f.key]: value };
  const list = args[f.key].map((item, i) => (i === f.index ? { ...item, text: value } : item));
  return { ...args, [f.key]: list };
}

/** A change the analyst wants to save: Approve, Edit (its text) or Reject (with an optional reason). */
export function ConfirmCard({ pending, busy, onAnswer }) {
  const [mode, setMode] = useState(null); // null | "edit" | "reject"
  const [args, setArgs] = useState(pending.args || {});
  const [reason, setReason] = useState("");
  const fields = cardFields(pending.args);
  const canEdit = pending.count === 1 && fields.some((f) => f.editable);

  return (
    <div className="confirm-card" role="group" aria-label="The analyst wants to save a change">
      <p className="strong">{CONFIRM_TITLE[pending.tool] || "Save this change?"}</p>
      {pending.count > 1 && <p className="small muted">{pending.count} changes, answered together.</p>}

      {fields
        .filter((f) => mode !== "edit" || !f.editable)
        .map((f) => (
          <div key={`${f.key}-${f.index ?? ""}`} className="confirm-field">
            <span className="small muted">{f.label}</span>
            <p>{fieldValue(pending.args, f)}</p>
          </div>
        ))}

      {mode === "edit" &&
        fields
          .filter((f) => f.editable)
          .map((f) => (
          <label key={`${f.key}-${f.index ?? ""}`} className="field">
            <span className="small">{f.label}</span>
            <textarea
              rows={3}
              value={fieldValue(args, f)}
              onChange={(e) => setArgs((prev) => withField(prev, f, e.target.value))}
            />
          </label>
        ))}

      {mode === "reject" && (
        <label className="field">
          <span className="small">Why? (optional, tells the analyst what to change)</span>
          <textarea rows={2} maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
      )}

      <div className="row">
        {mode === null && (
          <>
            <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => onAnswer({ decision: "approve" })}>
              Approve
            </button>
            {canEdit && (
              <button type="button" className="btn btn-sm" disabled={busy} onClick={() => setMode("edit")}>
                Edit
              </button>
            )}
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => setMode("reject")}>
              Reject
            </button>
          </>
        )}
        {mode === "edit" && (
          <>
            <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => onAnswer({ decision: "edit", args })}>
              Save my version
            </button>
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => setMode(null)}>
              Cancel
            </button>
          </>
        )}
        {mode === "reject" && (
          <>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              disabled={busy}
              onClick={() => onAnswer(reason.trim() ? { decision: "reject", message: reason.trim() } : { decision: "reject" })}
            >
              Reject
            </button>
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => setMode(null)}>
              Cancel
            </button>
          </>
        )}
      </div>
    </div>
  );
}