import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatDate } from "../api.js";
import { EmptyState, PageGuide, Status, classPath } from "../components/ui.jsx";
import { groupByModule, mergeAssignmentRows } from "./assignments.js";

const TYPE = { essay: "Essay", quiz: "Quiz" };
const grade = (g) => String(g).replace("-", "–");

/** One assignment: its type, due date and focus skills, then each class's results. */
function AssignmentCard({ a }) {
  const titleId = `assign-${a.key}`;
  return (
    <section className="card stack-sm" aria-labelledby={titleId}>
      <div className="row-between wrap">
        <h3 id={titleId} className="section-title">
          {a.title}
        </h3>
        <p className="tag-row">
          {a.type && <span className="tag">{TYPE[a.type] || a.type}</span>}
          {a.due && <span className="tag">Due {formatDate(a.due)}</span>}
        </p>
      </div>
      {a.focus.length > 0 && (
        <p className="small">
          <strong>Focus skills:</strong>{" "}
          {a.focus
            .map((f) => (f.reviewed === false ? `${f.concept_name} (not reviewed by SASS)` : f.concept_name))
            .join(", ")}
        </p>
      )}
      <div className="table-box">
        <table>
          <thead>
            <tr>
              <th>Class</th>
              <th className="num" title="Students with at least one growth area, of those whose work was reviewed">
                Students with a growth area
              </th>
              <th>Top skills to reteach (students)</th>
            </tr>
          </thead>
          <tbody>
            {a.classes.map((c) => (
              <tr key={c.assignmentId}>
                <td>
                  <Link to={`${classPath(c.classroomId, "assignments")}?assignment=${encodeURIComponent(c.assignmentId)}`}>
                    {c.name}
                  </Link>
                </td>
                <td className="num nowrap">
                  {c.reviewed ? `${c.students_flagged} of ${c.reviewed}` : <span className="muted">Not reviewed yet</span>}
                </td>
                <td className="small">
                  {c.top_skills.length === 0 ? (
                    <span className="muted">{c.reviewed ? "Nothing flagged" : "—"}</span>
                  ) : (
                    <ul className="plain-list top-skills">
                      {c.top_skills.map((s) => (
                        <li key={s.concept_name}>
                          <strong>{s.concept_name}</strong> · {s.students} {s.students === 1 ? "student" : "students"}{" "}
                          <span className="muted">· Gr {s.grades.map(grade).join(", ")}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/**
 * Every assignment across the teacher's classes, listed once even when several
 * classes use it, grouped by unit (the newest unit open), with each class's results under it.
 * One GET /classrooms/{id}/assignments per class.
 */
export default function AssignmentsPage() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);
  const [type, setType] = useState("");
  const [unit, setUnit] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    let active = true;
    (async () => {
      const classes = await api.classrooms();
      const perClass = await Promise.all(
        (classes || []).map(async (classroom) => {
          const d = await api.assignments(classroom.id).catch(() => null);
          return { classroom, rows: d?.assignments || [] };
        })
      );
      return mergeAssignmentRows(perClass);
    })()
      .then((merged) => active && setItems(merged))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, []);

  const units = useMemo(() => groupByModule(items || []).map((g) => g.module), [items]);
  const q = query.trim().toLowerCase();
  const shown = (items || []).filter(
    (a) => (!type || a.type === type) && (!unit || a.module === unit) && (!q || a.title.toLowerCase().includes(q))
  );
  const groups = groupByModule(shown);
  const filtering = Boolean(type || unit || q);

  return (
    <div className="page-wrap">
      <header className="page-head">
        <h1>Assignments</h1>
        <p className="muted">Each assignment once, by unit, with how every class that used it did.</p>
      </header>
      <Status loading={!items && !error} error={error}>
        {items && items.length === 0 && (
          <EmptyState title="No assignments yet">Assignments appear once they're synced from the LMS.</EmptyState>
        )}
        {items && items.length > 0 && (
          <div className="stack">
            <div className="toolbar card">
              <label className="field-inline">
                Unit
                <select aria-label="Unit" value={unit} onChange={(e) => setUnit(e.target.value)}>
                  <option value="">All units</option>
                  {units.map((u) => (
                    <option key={u} value={u}>
                      {u}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field-inline">
                Type
                <select aria-label="Type" value={type} onChange={(e) => setType(e.target.value)}>
                  <option value="">Any</option>
                  <option value="essay">Essay</option>
                  <option value="quiz">Quiz</option>
                </select>
              </label>
              <label className="field-inline">
                Search
                <input
                  type="search"
                  aria-label="Find an assignment"
                  placeholder="Title"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
              <span className="small muted">
                {shown.length} of {items.length} assignments
              </span>
            </div>
            <PageGuide>
              The newest unit is open; click an older unit to see its assignments. Click a class to see that class's
              results for the assignment, skill by skill and student by student.
            </PageGuide>
            {groups.length === 0 && <p className="notice">No assignments match these filters.</p>}
            {groups.map((g, i) => (
              <details
                key={g.module}
                className="unit-group"
                role="group"
                aria-label={g.module}
                open={i === 0 || filtering}
              >
                <summary>
                  <span className="unit-title">{g.module}</span>
                  <span className="small muted">
                    {" "}
                    · {g.items.length} {g.items.length === 1 ? "assignment" : "assignments"}
                  </span>
                </summary>
                <div className="stack">
                  {g.items.map((a) => (
                    <AssignmentCard key={a.key} a={a} />
                  ))}
                </div>
              </details>
            ))}
          </div>
        )}
      </Status>
    </div>
  );
}
