import { useEffect, useState } from "react";
import { api, formatDate } from "../api.js";
import { EmptyState, PageGuide, Status } from "../components/ui.jsx";

/**
 * "AI summary" tab on a student's page (backend PRs #51-#53).
 * Teacher/principal: AI summaries per assignment, AI overview, comments.
 * Student (studentMode): only their released summaries, with a reply box.
 */
export default function AiSummaryTab({ studentId, classroomId, studentMode = false, canComment = false }) {
  return studentMode ? (
    <StudentSummaries studentId={studentId} />
  ) : (
    <TeacherSummaries studentId={studentId} classroomId={classroomId} canComment={canComment} />
  );
}

// ---------- shared pieces ----------

function AiBadge() {
  return (
    <span className="tag" title="Written by the AI, not by a teacher">
      AI-written
    </span>
  );
}

function InjectionWarning() {
  return (
    <p className="notice warn-note small" role="note">
      The student's essay may have tried to steer the AI. Read this summary with care.
    </p>
  );
}

const AUTHOR = { teacher: "Teacher", student: "Student" };

function CommentList({ comments }) {
  if (!comments?.length) return null;
  return (
    <ul className="comment-list">
      {comments.map((c) => (
        <li key={c.comment_id} className="comment">
          <p className="small muted">
            <strong>{AUTHOR[c.author_role] || c.author_role}</strong> · {formatDate(c.created_at, { withTime: true })}
            {c.for_student && <span className="tag">For the student</span>}
          </p>
          <p>{c.body}</p>
        </li>
      ))}
    </ul>
  );
}

/** A text box with Save. allowForStudent adds the "For the student" checkbox (teachers only). */
/**
 * A button ("Add comment" / "Reply") that opens a text box with Save and Cancel.
 * allowForStudent adds the "For the student" checkbox (teachers only).
 */
function CommentBox({ label, buttonLabel, maxLength, allowForStudent = false, onSave }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [forStudent, setForStudent] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const close = () => {
    setOpen(false);
    setText("");
    setForStudent(false);
    setError(null);
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await onSave(text.trim(), forStudent);
      close();
    } catch (e) {
      setError(e.message || "Couldn't save the comment.");
    } finally {
      setSaving(false);
    }
  };

  if (!open) {
    return (
      <button type="button" className="btn btn-sm" onClick={() => setOpen(true)}>
        {buttonLabel}
      </button>
    );
  }

  return (
    <div className="answer-form">
      <label className="field">
        <span className="small">{label}</span>
        <textarea
          rows={2}
          maxLength={maxLength}
          value={text}
          aria-label={label}
          autoFocus
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      {allowForStudent && (
        <label className="small row">
          <input type="checkbox" checked={forStudent} onChange={(e) => setForStudent(e.target.checked)} />
          For the student (shapes the summary the student sees)
        </label>
      )}
      {error && <p className="error small">{error}</p>}
      <div className="row">
        <button type="button" className="btn btn-sm btn-primary" disabled={saving || !text.trim()} onClick={save}>
          {saving ? "Saving…" : "Save"}
        </button>
        <button type="button" className="btn btn-sm" onClick={close} disabled={saving}>
          Cancel
        </button>
      </div>
    </div>
  );
}
// ---------- teacher view ----------
/** e.g. "3 assignments summarized · 2 released · 1 not released yet" */
function statusLine(list) {
  const released = list.filter((a) => a.student_summary_released).length;
  const waiting = list.filter((a) => a.student_summary && !a.student_summary_released).length;
  const parts = [`${list.length} ${list.length === 1 ? "assignment" : "assignments"} summarized`];
  if (released) parts.push(`${released} released`);
  if (waiting) parts.push(`${waiting} not released yet`);
  return parts.join(" · ");
}
function TeacherSummaries({ studentId, classroomId, canComment }) {
  const [summaries, setSummaries] = useState(null);
  const [overviews, setOverviews] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    setSummaries(null);
    setOverviews(null);
    setError(null);
    Promise.all([
      api.assignmentSummaries(studentId, { classroomId }),
      api.studentOverview(studentId, { classroomId }),
    ])
      .then(([s, o]) => {
        if (!active) return;
        setSummaries(s.assignments || []);
        setOverviews(o.overviews || []);
      })
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [studentId, classroomId]);

  // add a saved comment to the right card without reloading the tab
  const addSummaryComment = (assignmentId, saved) =>
    setSummaries((prev) =>
      prev.map((a) => (a.assignment_id === assignmentId ? { ...a, comments: [...a.comments, saved] } : a))
    );
  const addOverviewComment = (cid, saved) =>
    setOverviews((prev) => prev.map((o) => (o.classroom_id === cid ? { ...o, comments: [...o.comments, saved] } : o)));

  return (
    <Status loading={(!summaries || !overviews) && !error} error={error}>
      {summaries && overviews && (
        <>
           <PageGuide>
            The AI writes these after each review.
            {canComment &&
              ' Your comments shape the next version, and a comment marked "For the student" shapes the summary the student sees.'}
          </PageGuide>
       

          <h2 className="section-title">Overview</h2>
          {overviews.length === 0 ? (
            <EmptyState title="No overview yet">The AI writes one after the class's next analysis.</EmptyState>
          ) : (
            overviews.map((o) => (
              <OverviewCard
                key={o.classroom_id}
                overview={o}
                canComment={canComment}
                onSaved={(saved) => addOverviewComment(o.classroom_id, saved)}
              />
            ))
          )}

          <h2 className="section-title">Assignments</h2>
          {summaries.length > 0 && <p className="small muted">{statusLine(summaries)}</p>}
          {summaries.length === 0 ? (
            <EmptyState title="No assignment summaries yet">They appear after an assignment is reviewed.</EmptyState>
          ) : (
            summaries.map((a,i) => (
              <AssignmentCard
                key={a.assignment_id}
                item={a}
                defaultOpen={i === 0}
                canComment={canComment}
                onSaved={(saved) => addSummaryComment(a.assignment_id, saved)}
              />
            ))
          )}
        </>
      )}
    </Status>
  );
}

function OverviewCard({ overview: o, canComment, onSaved }) {
  const latest = o.latest;
  return (
    <section className="card" aria-label={`Overview for ${o.classroom_name}`}>
      <p className="row small">
        <AiBadge />
        <span className="tag">{latest.source_label}</span>
        <span className="muted">{formatDate(latest.created_at)}</span>
      </p>
      <p>{latest.body}</p>
      {o.history.length > 0 && (
        <details>
          <summary className="small">Earlier versions ({o.history.length})</summary>
          {o.history.map((h) => (
            <div key={h.overview_id} className="small">
              <p className="muted">
                {formatDate(h.created_at)} · {h.source_label}
              </p>
              <p>{h.body}</p>
            </div>
          ))}
        </details>
      )}
      <CommentList comments={o.comments} />
      {canComment && (
        <CommentBox
          label="Comment on this overview"
          buttonLabel="Add comment"
          maxLength={2000}
          allowForStudent
          onSave={async (text, forStudent) => onSaved(await api.commentOnOverview(latest.overview_id, text, forStudent))}
        />
      )}
    </section>
  );
}

function AssignmentCard({ item: a, defaultOpen = false, canComment, onSaved }) {
  const teacher = a.teacher_summary;
  const student = a.student_summary;
  const flagged = teacher?.injection_suspected || student?.injection_suspected;
  const status = !student ? "No student version yet" : a.student_summary_released ? "Released" : "Not released yet";
  const statusClass = !student ? "" : a.student_summary_released ? "tag-ok" : "tag-warn";
  return (
    <section className="card" aria-label={`Summary for ${a.assignment_title}`}>
      <details className="ai-assignment" open={defaultOpen}>
        <summary>
          <span className="ai-assignment-caret" aria-hidden="true">▸</span>
          <strong className="ai-assignment-title">{a.assignment_title}</strong>
          <span className="small muted">
            {a.reviewed_at ? `Reviewed ${formatDate(a.reviewed_at)}` : ""}
            {a.teacher_versions > 1 ? ` · ${a.teacher_versions} versions` : ""}
          </span>
          <span className={`tag ${statusClass}`}>{status}</span>
          {a.comments.length > 0 && (
            <span className="small muted">
              {a.comments.length} {a.comments.length === 1 ? "comment" : "comments"}
            </span>
          )}
        </summary>

        {flagged && <InjectionWarning />}

        {teacher && (
          <div>
            <p className="row small">
              <strong>{canComment ? "For you" : "Teacher version"}</strong> <AiBadge />
            </p>
            <p>{teacher.body}</p>
          </div>
        )}

        {student && (
          <div className="student-version">
            <p className="small">
              <strong>Student version</strong>
            </p>
            <p>{student.body}</p>
          </div>
        )}

        <CommentList comments={a.comments} />
        {/* comments go on the teacher version; "For the student" shapes the student version */}
        {canComment && teacher && (
          <CommentBox
            label="Comment on this summary"
            buttonLabel="Add comment"
            maxLength={2000}
            allowForStudent
            onSave={async (text, forStudent) => onSaved(await api.commentOnSummary(teacher.summary_id, text, forStudent))}
          />
        )}
      </details>
    </section>
  );
}
// ---------- student view ----------

function StudentSummaries({ studentId }) {
  const [summaries, setSummaries] = useState(null);
  const [error, setError] = useState(null);
  const [thanks, setThanks] = useState({}); // summary_id -> the backend's thank-you message

  useEffect(() => {
    let active = true;
    setSummaries(null);
    setError(null);
    api
      .mySummaries(studentId)
      .then((d) => active && setSummaries(d.summaries || []))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [studentId]);

  const reply = async (summaryId, text) => {
    const saved = await api.replyToSummary(summaryId, text);
    setSummaries((prev) =>
      prev.map((s) =>
        s.summary_id === summaryId
          ? { ...s, my_comments: [...s.my_comments, { comment_id: saved.comment_id, body: text, created_at: saved.created_at }] }
          : s
      )
    );
    setThanks((prev) => ({ ...prev, [summaryId]: saved.message }));
  };

  return (
    <Status loading={!summaries && !error} error={error}>
      {summaries &&
        (summaries.length === 0 ? (
          <EmptyState title="No summaries yet">Your teacher shares one after reviewing your work.</EmptyState>
        ) : (
          summaries.map((s) => (
            <section key={s.summary_id} className="card" aria-label={`Summary for ${s.assignment_title}`}>
              <h3 className="section-title">{s.assignment_title}</h3>
              <p className="row small">
                <AiBadge />
                <span className="muted">Shared {formatDate(s.released_at)}</span>
              </p>
              <p>{s.body}</p>
              {s.my_comments.length > 0 && (
                <ul className="comment-list">
                  {s.my_comments.map((c) => (
                    <li key={c.comment_id} className="comment">
                      <p className="small muted">
                        <strong>You</strong> · {formatDate(c.created_at, { withTime: true })}
                      </p>
                      <p>{c.body}</p>
                    </li>
                  ))}
                </ul>
              )}
              {thanks[s.summary_id] && (
                <p className="notice small" role="status">
                  {thanks[s.summary_id]}
                </p>
              )}
              <CommentBox label="Reply to your teacher" buttonLabel="Reply" maxLength={1000} onSave={(text) => reply(s.summary_id, text)} />
            </section>
          ))
        ))}
    </Status>
  );
}