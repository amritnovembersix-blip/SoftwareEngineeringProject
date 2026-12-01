import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, shortId } from "../api.js";
import { PageGuide, Status, studentPath } from "../components/ui.jsx";

export { studentPath };

const POLL_MS = 2000;
const FLASH_MS = 1600;

// Remember a running review per class, so reloading the page keeps showing its progress.
const runKey = (classroomId) => `sass-run-${classroomId}`;
// When Review class was last clicked for this class: students reviewed since then are marked "New".
/** 83 -> "1:23" */
const formatElapsed = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
const startKey = (classroomId) => `sass-review-start-${classroomId}`;
const saveStart = (classroomId, iso) => {
  try {
    sessionStorage.setItem(startKey(classroomId), iso);
  } catch {
    /* storage unavailable: no New badges */
  }
};
const loadStart = (classroomId) => {
  try {
    return sessionStorage.getItem(startKey(classroomId));
  } catch {
    return null;
  }
};
const saveRun = (classroomId, runId) => {
  try {
    if (runId) sessionStorage.setItem(runKey(classroomId), runId);
    else sessionStorage.removeItem(runKey(classroomId));
  } catch {
    /* storage unavailable: progress still works until the page reloads */
  }
};
const loadRun = (classroomId) => {
  try {
    return sessionStorage.getItem(runKey(classroomId));
  } catch {
    return null;
  }
};

const STATUS_LABEL = {
  not_reviewed: "Not reviewed yet",
  in_progress: "Reviewing",
  succeeded: "Reviewed",
  failed: "Review failed",
};
const STATUS_ORDER = { failed: 0, in_progress: 1, not_reviewed: 2, succeeded: 3 };

const FILTERS = [
  { key: "all", label: "All", test: () => true },
  { key: "not_reviewed", label: "Not reviewed", test: (s) => s.review_status !== "succeeded" },
  { key: "succeeded", label: "Reviewed", test: (s) => s.review_status === "succeeded" },
];

const SORTS = {
  student: (a, b) => a.student_id.localeCompare(b.student_id),
  status: (a, b) => (STATUS_ORDER[a.review_status] ?? 9) - (STATUS_ORDER[b.review_status] ?? 9),
  findings: (a, b) => a.finding_count - b.finding_count,
};

const finished = (status) => status === "succeeded" || status === "failed";

// Class tab "Students & reviews": GET /classrooms/{id}/students, plus the "Review class" button
// (POST /classrooms/{id}/reviews, then GET /reviews/{run_id} every 2 s).
export default function StudentsPage() {
  const { classroomId } = useParams();
  const navigate = useNavigate();
  const [classroom, setClassroom] = useState(null);
  const [students, setStudents] = useState(null);
  const [error, setError] = useState(null);
  const [run, setRun] = useState(null); // backend progress: {status, done, total, failed, message, ...}
  const [reviewError, setReviewError] = useState(null);
  const [showBanner, setShowBanner] = useState(false);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [sort, setSort] = useState({ key: "student", dir: 1 });
  const [flash, setFlash] = useState(() => new Set());
  const [reviewStart, setReviewStart] = useState(() => loadStart(classroomId));
  const isNew = (s) => Boolean(reviewStart && s.reviewed_at && s.reviewed_at >= reviewStart);
  const [now, setNow] = useState(() => Date.now());
  const timer = useRef(null);
  const lastStatus = useRef(new Map());

  // Load the class and its students. Rows whose review just finished flash briefly.
  const loadStudents = useCallback(() => {
    return Promise.all([api.classrooms(), api.students(classroomId)])
      .then(([classrooms, rows]) => {
        setClassroom(classrooms.find((c) => c.id === classroomId) || { id: classroomId, name: classroomId });
        const fresh = new Set();
        for (const s of rows) {
          const before = lastStatus.current.get(s.student_id);
          if (before && before !== "succeeded" && s.review_status === "succeeded") fresh.add(s.student_id);
          lastStatus.current.set(s.student_id, s.review_status);
        }
        if (fresh.size) {
          setFlash(fresh);
          setTimeout(() => setFlash(new Set()), FLASH_MS);
        }
        setStudents(rows);
      })
      .catch((e) => setError(e));
  }, [classroomId]);

  const poll = useCallback(
    (runId) => {
      api
        .reviewProgress(runId)
        .then((p) => {
          setRun(p);
          loadStudents(); // rows flip to "Reviewed" one by one while the review runs
          if (finished(p.status)) {
            saveRun(classroomId, null);
            setShowBanner(true);
          } else {
            timer.current = setTimeout(() => poll(runId), POLL_MS);
          }
        })
        .catch((e) => {
          saveRun(classroomId, null);
          setRun(null);
          setReviewError(e.message);
        });
    },
    [classroomId, loadStudents]
  );

  useEffect(() => {
    lastStatus.current = new Map();
    loadStudents();
    const saved = loadRun(classroomId);
    if (saved) poll(saved);
    return () => clearTimeout(timer.current);
  }, [classroomId, loadStudents, poll]);

  const startReview = () => {
    const started = new Date().toISOString();
    saveStart(classroomId, started);
    setReviewStart(started);
    setReviewError(null);
    setShowBanner(false);
    setRun({ status: "queued", done: 0, total: students ? students.length : 0 });
    api
      .startReview(classroomId)
      .then(({ run_id }) => {
        saveRun(classroomId, run_id);
        poll(run_id);
      })
      .catch((e) => {
        setRun(null);
        setReviewError(e.message);
      });
  };

  // "New" (reviewed since Review class was last clicked) joins the filters while there are any.
  const filters = useMemo(() => {
    const anyNew = (students || []).some(isNew);
    return anyNew ? [...FILTERS, { key: "new", label: "New", test: isNew }] : FILTERS;
  }, [students, reviewStart]); // eslint-disable-line react-hooks/exhaustive-deps
  const newCount = (students || []).filter(isNew).length;

  const counts = useMemo(() => {
    const all = students || [];
    return Object.fromEntries(filters.map((f) => [f.key, all.filter(f.test).length]));
  }, [students, filters]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const test = (filters.find((f) => f.key === filter) || FILTERS[0]).test;
    return (students || [])
      .filter((s) => test(s) && (!q || s.student_id.toLowerCase().includes(q)))
      .sort((a, b) => SORTS[sort.key](a, b) * sort.dir || SORTS.student(a, b));
  }, [students, query, filter, sort, filters]);

  const toggleSort = (key) =>
    setSort((s) => (s.key === key ? { key, dir: -s.dir } : { key, dir: key === "findings" ? -1 : 1 }));
  const sortMark = (key) => (sort.key === key ? (sort.dir === 1 ? " ↑" : " ↓") : "");
  const ariaSort = (key) => (sort.key === key ? (sort.dir === 1 ? "ascending" : "descending") : "none");

  const running = run && !finished(run.status);
  useEffect(() => {
    if (!running) return undefined;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [running]);
  const elapsed = reviewStart ? Math.max(0, Math.floor((now - Date.parse(reviewStart)) / 1000)) : 0;
  const reviewed = counts.succeeded || 0;
  // The table can refresh a moment before the progress count, so show whichever is further along.
  const done = run ? Math.min(run.total || 0, Math.max(run.done || 0, running ? reviewed : 0)) : 0;
  // Essays already reviewed are skipped in a second, so the bar counts only the new ones.
  const skipped = run?.skipped || 0;
  const goal = run ? Math.max((run.total || 0) - skipped, 0) : 0;
  const newDone = run ? (skipped ? run.completed || 0 : done) : 0;
  const barMax = skipped ? goal : run?.total || 0;
  const fill = barMax ? Math.round((newDone / barMax) * 100) : 0;
  const hadProblems = run && (run.failed > 0 || run.not_started > 0 || run.status === "failed");
  const firstReviewed = (students || []).filter((s) => s.review_status === "succeeded").sort(SORTS.student)[0];

  return (
    <Status loading={!students && !error} error={error}>
      <div className="row-between wrap section-gap">
        <PageGuide>
          Every student in the class and whether the AI has reviewed their latest essay ({reviewed} of{" "}
          {students && students.length} so far). Click <strong>Review class</strong> to have the AI read the essays,
          then click a student to see what it found.
        </PageGuide>
        <button type="button" className="btn btn-primary" onClick={startReview} disabled={running}>
          {running ? (
            <>
              <span className="spinner" aria-hidden="true" /> Reviewing…
            </>
          ) : (
            "Review class"
          )}
        </button>
      </div>

      {run && running && (
        <div className={`progress-panel ${run.status}`} role="status" aria-live="polite">
          <div className="row-between">
            <strong>{run.message || `Reviewing… ${done} of ${run.total} done.`}</strong>
            <span className="small muted">
              {skipped ? `${newDone} of ${goal} new` : `${done} of ${run.total}`}
            </span>
          </div>
          <div
            className="bar"
            role="progressbar"
            aria-label="Review progress"
            aria-valuemin={0}
            aria-valuemax={barMax}
            aria-valuenow={newDone}
          >
            <div className="bar-fill moving" style={{ width: `${Math.max(fill, 4)}%` }} />
          </div>
          <p className="small muted">
            {formatElapsed(elapsed)} elapsed. Each essay takes the AI about a minute and a half; several run at once.
            Rows update as they finish.
          </p>
        </div>
      )}

      {showBanner && run && (
        <div className={`banner ${hadProblems ? "failed" : "succeeded"}`} role="status">
          <div>
            <strong>{run.message || (hadProblems ? "The review finished with errors." : `All ${run.total} essays reviewed.`)}</strong>{" "}
            {!hadProblems && <span className="muted">Open any student to see what the AI found.</span>}
          </div>
          <div className="row">
            {newCount > 0 ? (
              <button type="button" className="btn btn-primary btn-sm" onClick={() => setFilter("new")}>
                {`See the ${newCount} new ${newCount === 1 ? "result" : "results"}`}
              </button>
            ) : (
              firstReviewed && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => navigate(studentPath(classroomId, firstReviewed.student_id))}
                >
                  See what the AI found →
                </button>
              )
            )}
            <button type="button" className="btn btn-sm" onClick={() => setShowBanner(false)}>
              Dismiss
            </button>
          </div>
        </div>
      )}
      {reviewError && (
        <p className="notice error" role="alert">
          Couldn't start the review: {reviewError}
        </p>
      )}

      {students && students.length === 0 && <p className="notice">No students are enrolled in this class.</p>}

      {students && students.length > 0 && (
        <>
          <div className="toolbar">
            <label className="search">
              <span className="visually-hidden">Search students</span>
              <input
                id="student-search"
                type="search"
                placeholder="Find a student by ID, e.g. 19b1"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <div className="chips" role="group" aria-label="Filter by review status">
              {filters.map((f) => (
                <button
                  key={f.key}
                  type="button"
                  className="chip"
                  aria-pressed={filter === f.key}
                  onClick={() => setFilter(f.key)}
                >
                  {f.label} <span className="chip-count">{counts[f.key]}</span>
                </button>
              ))}
            </div>
            {filter !== "all" && (
              <button type="button" className="btn btn-sm" onClick={() => setFilter("all")}>
                Show everyone
              </button>
            )}
          </div>

          <div className="table-box">
            <table>
              <thead>
                <tr>
                  <th aria-sort={ariaSort("student")}>
                    <button type="button" className="th-btn" onClick={() => toggleSort("student")}>
                      Student{sortMark("student")}
                    </button>
                  </th>
                  <th>Latest essay</th>
                  <th aria-sort={ariaSort("status")}>
                    <button type="button" className="th-btn" onClick={() => toggleSort("status")}>
                      AI review{sortMark("status")}
                    </button>
                  </th>
                  <th className="num" aria-sort={ariaSort("findings")}>
                    <button type="button" className="th-btn" onClick={() => toggleSort("findings")}>
                      Flagged on this essay{sortMark("findings")}
                    </button>
                  </th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {visible.map((s) => {
                  const canOpen = s.review_status === "succeeded";
                  const to = studentPath(classroomId, s.student_id, { assignmentId: s.assignment_id });
                  return (
                    <tr
                      key={s.student_id}
                      className={`${canOpen ? "row-link" : ""} ${flash.has(s.student_id) ? "row-flash" : ""}`}
                      onClick={canOpen ? () => navigate(to) : undefined}
                    >
                      <td className="mono" title={s.student_id}>
                        {canOpen ? (
                          <Link to={to} onClick={(e) => e.stopPropagation()}>
                            {shortId(s.student_id)}
                          </Link>
                        ) : (
                          shortId(s.student_id)
                        )}
                      </td>
                      <td className="muted">{s.assignment_title || "—"}</td>
                      <td>
                        <span className={`pill pill-${s.review_status}`}>
                          {STATUS_LABEL[s.review_status] || s.review_status}
                        </span>
                        {isNew(s) && (
                          <span className="pill pill-new" title="Reviewed by the last Review class">
                            New
                          </span>
                        )}
                      </td>
                      <td className="num">{s.finding_count}</td>
                      <td className="right link-cell">{canOpen && <span className="link-text">Open student →</span>}</td>
                    </tr>
                  );
                })}
                {visible.length === 0 && (
                  <tr>
                    <td colSpan={5} className="empty-row">
                      No students match.{" "}
                      <button
                        type="button"
                        className="btn-link-inline"
                        onClick={() => {
                          setQuery("");
                          setFilter("all");
                        }}
                      >
                        Clear filters
                      </button>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
      <p className="small muted">Student IDs are anonymous. Essay text is never stored or shown.</p>
    </Status>
  );
}