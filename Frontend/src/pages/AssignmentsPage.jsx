import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatDate, plural } from "../api.js";
import { EmptyState, PageGuide, Status, classPath } from "../components/ui.jsx";
import { groupFindingsByAssignment, loadFindingsByStudent, mergeAcrossClasses } from "./assignments.js";

/**
 * Every assignment across the teacher's classes, listed once even when several classes use it,
 * with each class's results under it. Built from findings; descriptions and target standards
 * need an assignments endpoint (team issue #41).
 */
export default function AssignmentsPage() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    (async () => {
      const classes = await api.classrooms();
      const perClass = await Promise.all(
        (classes || []).map(async (classroom) => {
          const students = await api.students(classroom.id).catch(() => []);
          const byStudent = await loadFindingsByStudent(students.map((s) => s.student_id));
          return { classroom, groups: groupFindingsByAssignment(byStudent) };
        })
      );
      return mergeAcrossClasses(perClass);
    })()
      .then((merged) => active && setItems(merged))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="page-wrap">
      <header className="page-head">
        <h1>Assignments</h1>
        <p className="muted">Each assignment once, with how every class that used it did.</p>
      </header>
      <Status loading={!items && !error} error={error}>
        {items && items.length === 0 && (
          <EmptyState title="No reviewed assignments yet">Assignments appear once the AI has reviewed work on them.</EmptyState>
        )}
        {items && items.length > 0 && (
          <div className="stack">
            <PageGuide>Click a class to see that class's results for the assignment, student by student.</PageGuide>
            {items.map((a) => (
              <section key={a.key} className="card" aria-label={a.title}>
                <h2 className="section-title">
                  {a.title} <span className="muted small">· latest work {formatDate(a.date)}</span>
                </h2>
                <ul className="plain-list">
                  {a.classes.map((c) => (
                    <li key={c.assignmentId} className="row-between">
                      <Link to={`${classPath(c.classroomId, "assignments")}?assignment=${encodeURIComponent(c.assignmentId)}`}>
                        {c.name}
                      </Link>
                      <span className="muted small">
                        {plural(c.total, "thing")} flagged for {plural(c.studentCount, "student")}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </Status>
    </div>
  );
}
