import { useEffect, useState } from "react";
import { api, formatDate, shortId } from "../../api.js";
import { EmptyState, PageGuide, Status } from "../../components/ui.jsx";
import { Steps } from "./AnalystTab.jsx";

/**
 * "Reports" tab: every class review, newest first (backend PR #55). Click one to see its steps,
 * the students it covered and the analyst's questions. Teachers and principals can read it.
 */

const STATUS_CLASS = { open: "tag-warn", closed: "tag-ok", incomplete: "" };
const LIST_LABEL = { flagged: "Flagged students", commenter: "Students who commented", other: "Other students" };
const STUDENT_STATUS = { pending: "Not discussed yet", discussed: "Discussed", skipped: "Skipped" };
const QUESTION_STATUS = { open: "Open", answered: "Answered", dismissed: "Dismissed" };

export default function ReportsTab({ ctx }) {
  const { classroomId } = ctx;
  const [reports, setReports] = useState(null);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    let active = true;
    setReports(null);
    setError(null);
    setSelected(null);
    api
      .classReports(classroomId)
      .then((d) => active && setReports(d.reports || []))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [classroomId]);

  return (
    <Status loading={!reports && !error} error={error}>
      {reports &&
        (reports.length === 0 ? (
          <EmptyState title="No class reviews yet">Start one on the Class review tab.</EmptyState>
        ) : (
          <div className="stack">
            <PageGuide>Every class review with the analyst, newest first. Click one to see what it covered.</PageGuide>
            <div className="table-box card">
              <table>
                <thead>
                  <tr>
                    <th>Assignment</th>
                    <th>Status</th>
                    <th>Started</th>
                    <th>Students</th>
                    <th>Questions</th>
                  </tr>
                </thead>
                <tbody>
                  {reports.map((r) => (
                    <tr
                      key={r.report_id}
                      className={`row-link${selected === r.report_id ? " selected" : ""}`}
                      onClick={() => setSelected(r.report_id)}
                    >
                      <td>
                        <button type="button" className="btn-link-inline" onClick={() => setSelected(r.report_id)}>
                          {r.assignment_title}
                        </button>
                      </td>
                      <td className="nowrap">
                        <span className={`tag ${STATUS_CLASS[r.status] || ""}`}>{r.status_label}</span>
                      </td>
                      <td className="small nowrap">{formatDate(r.opened_at)}</td>
                      <td className="small">
                        {r.student_count}
                        {r.students_pending ? ` (${r.students_pending} not discussed)` : ""}
                      </td>
                      <td className="small">{r.question_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {selected && <ReportDetail key={selected} classroomId={classroomId} reportId={selected} />}
          </div>
        ))}
    </Status>
  );
}

function ReportDetail({ classroomId, reportId }) {
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    api
      .classReport(classroomId, reportId)
      .then((d) => active && setReport(d))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [classroomId, reportId]);

  const byList = {};
  for (const s of report?.students || []) (byList[s.list] ||= []).push(s);

  return (
    <Status loading={!report && !error} error={error}>
      {report && (
        <section className="card stack" aria-label={`Report for ${report.assignment_title}`}>
          <h2 className="section-title">
            {report.assignment_title}{" "}
            <span className="muted small">
              · {formatDate(report.opened_at)}
              {report.closed_at ? ` to ${formatDate(report.closed_at)}` : ""}
            </span>
          </h2>
          <Steps steps={report.steps} />

          {Object.entries(byList).map(([list, students]) => (
            <div key={list}>
              <h3 className="small strong">{LIST_LABEL[list] || list}</h3>
              <ul className="report-students">
                {students.map((s) => (
                  <li key={s.student_id}>
                    <span className="mono" title={s.student_id}>{shortId(s.student_id)}</span>
                    
                    <span className={`tag ${s.status === "discussed" ? "tag-ok" : s.status === "pending" ? "tag-warn" : ""}`}>
                      {STUDENT_STATUS[s.status] || s.status}
                    </span>
                    {s.note && <span className="small muted">{s.note}</span>}
                  </li>
                ))}
              </ul>
            </div>
          ))}

          {report.questions.length > 0 && (
            <div>
              <h3 className="small strong">The analyst's questions</h3>
              <ul className="comment-list">
                {report.questions.map((q) => (
                  <li key={q.question_id} className="comment">
                    <p className="small muted">
                      {q.student_id ? `About ${shortId(q.student_id)} · ` : ""}
                      {QUESTION_STATUS[q.status] || q.status}
                    </p>
                    <p>{q.question}</p>
                    {q.answer && (
                      <p className="small">
                        <strong>Your answer:</strong> {q.answer}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}
    </Status>
  );
}