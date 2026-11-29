import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { formatDate, shortId } from "../../api.js";
import { EmptyState, PageGuide, SkillName, Status, studentPath } from "../../components/ui.jsx";
import { groupFindingsByAssignment, loadFindingsByStudent } from "../assignments.js";

/** The whole class's results for one assignment: who had what flagged, and the most-flagged skills. */
export default function ByAssignmentTab({ ctx }) {
  const { classroomId, students } = ctx;
  const [groups, setGroups] = useState(null);
  const [error, setError] = useState(null);
  const [params, setParams] = useSearchParams();

  useEffect(() => {
    if (!students) return undefined;
    let active = true;
    setGroups(null);
    loadFindingsByStudent(students.map((s) => s.student_id))
      .then((byStudent) => active && setGroups(groupFindingsByAssignment(byStudent)))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [students]);

  const wanted = params.get("assignment");
  const current = useMemo(
    () => (groups || []).find((g) => g.id === wanted) || (groups || [])[0],
    [groups, wanted]
  );

  return (
    <section aria-label="By assignment" className="stack">
      <Status loading={!groups && !error} error={error}>
        {groups && groups.length === 0 && (
          <EmptyState title="No reviewed assignments yet">
            Each assignment appears here once the AI has reviewed the class's work on it.
          </EmptyState>
        )}
        {current && (
          <>
            <div className="toolbar card">
              <label className="field-inline">
                Assignment
                <select
                  aria-label="Assignment"
                  value={current.id}
                  onChange={(e) => setParams({ assignment: e.target.value }, { replace: true })}
                >
                  {groups.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.title} ({formatDate(g.date)})
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <h3 className="section-title">
              {current.title} <span className="muted small">· first submitted {formatDate(current.date)}</span>
            </h3>
            <PageGuide>
              {current.total} {current.total === 1 ? "thing" : "things"} flagged for {current.students.length}{" "}
              {current.students.length === 1 ? "student" : "students"} on this assignment. Students with nothing flagged
              aren't listed. Click a student to see what was flagged.
            </PageGuide>

            <div className="stack">
              <section className="card" aria-labelledby="assign-skills-title">
                <h4 id="assign-skills-title">Most-flagged skills</h4>
                <ul className="plain-list">
                  {current.skills.slice(0, 5).map((s) => (
                    <li key={s.code} className="row-between">
                      <SkillName code={s.code} name={s.name} compact showCode />
                      <span className="muted small">{s.count}</span>
                    </li>
                  ))}
                </ul>
              </section>

              <div className="table-box">
                <table>
                  <thead>
                    <tr>
                      <th>Student</th>
                      <th className="num">Flagged on this assignment</th>
                    </tr>
                  </thead>
                  <tbody>
                    {current.students.map((s) => (
                      <tr key={s.student_id}>
                        <td className="mono">
                          <Link to={studentPath(classroomId, s.student_id, { assignmentId: current.id })}>
                            {shortId(s.student_id)}
                          </Link>
                        </td>
                        <td className="num">{s.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </Status>
    </section>
  );
}
