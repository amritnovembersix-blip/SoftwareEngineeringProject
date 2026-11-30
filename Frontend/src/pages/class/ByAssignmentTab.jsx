import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, formatDate, shortId } from "../../api.js";
import {
  EmptyState,
  PageGuide,
  StatCard,
  Status,
  gradeOf,
  studentPath,
} from "../../components/ui.jsx";
import { groupFindingsByAssignment, loadFindingsByStudent } from "../assignments.js";

const TYPE = { essay: "Essay", quiz: "Quiz" };
const BARS_SHOWN = 8; // skills besides the focus ones, before "Show all"
const NO_MODULE = "Other assignments";

/** "Revise and Edit · Gr 9–10" */
const skillLabel = (s) => {
  const g = gradeOf(s.concept_code);
  return `${s.concept_name || s.concept_code}${g ? ` · Gr ${g}` : ""}`;
};

/** One stacked bar per skill: how many reviewed students met it, had a growth area, or didn't show it. */
function SkillBars({ skills, reviewed }) {
  const [showAll, setShowAll] = useState(false);
  const focus = skills.filter((s) => s.focus);
  const others = skills.filter((s) => !s.focus);
  const shown = showAll ? others : others.slice(0, BARS_SHOWN);
  const bar = (s) => {
    const total = reviewed || s.meets + s.growth_area + s.not_evident || 1;
    const pct = (n) => `${(100 * n) / total}%`;
    const text = `${skillLabel(s)}: ${s.meets} meets, ${s.growth_area} growth area, ${s.not_evident} not evident`;
    return (
      <li key={s.concept_code} className="skill-bar-row">
        <span className="skill-bar-name" title={`Standard ${s.concept_code}`}>
          {skillLabel(s)}
        </span>
        <span className="skill-bar" role="img" aria-label={text} title={text}>
          <span className="seg seg-meets" style={{ width: pct(s.meets) }} />
          <span className="seg seg-growth" style={{ width: pct(s.growth_area) }} />
          <span className="seg seg-none" style={{ width: pct(s.not_evident) }} />
        </span>
        <span className="skill-bar-count small">
          {s.growth_area > 0
            ? `${s.growth_area} growth area`
            : s.meets > 0
              ? `${s.meets} meets`
              : "not shown by anyone"}
        </span>
      </li>
    );
  };
  return (
    <>
      <p className="legend">
        <span className="legend-item"><span className="legend-swatch seg-meets" aria-hidden="true" />Meets</span>
        <span className="legend-item"><span className="legend-swatch seg-growth" aria-hidden="true" />Growth area</span>
        <span className="legend-item"><span className="legend-swatch seg-none" aria-hidden="true" />Not shown in this work</span>
      </p>
      {focus.length > 0 && (
        <>
          <h5 className="small strong">Focus skills</h5>
          <ul className="skill-bars">{focus.map(bar)}</ul>
        </>
      )}
      {others.length > 0 && (
        <>
          <h5 className="small strong">{focus.length ? "Other skills the AI saw" : "Skills the AI saw"}</h5>
          <ul className="skill-bars">{shown.map(bar)}</ul>
          {others.length > BARS_SHOWN && (
            <button type="button" className="btn btn-sm" onClick={() => setShowAll((v) => !v)}>
              {showAll ? `Show the top ${BARS_SHOWN}` : `Show all ${others.length} skills`}
            </button>
          )}
        </>
      )}
    </>
  );
}

/** The whole class's results for one assignment: what it covered, how the class did on each skill, and who. */
export default function ByAssignmentTab({ ctx }) {
  const { classroomId, students } = ctx;
  const [groups, setGroups] = useState(null);
  const [error, setError] = useState(null);
  const [params, setParams] = useSearchParams();
  const [info, setInfo] = useState({}); // assignment id -> {due_at, module}
  const [summary, setSummary] = useState(null);

  useEffect(() => {
    let active = true;
    api
      .assignments(classroomId)
      .then((d) => active && setInfo(Object.fromEntries((d?.assignments || []).map((a) => [a.assignment_id, a]))))
      .catch(() => active && setInfo({}));
    return () => {
      active = false;
    };
  }, [classroomId]);

  useEffect(() => {
    if (!students) return undefined;
    let active = true;
    setGroups(null);
    loadFindingsByStudent(students.map((s) => s.student_id), classroomId)
      .then((byStudent) => active && setGroups(groupFindingsByAssignment(byStudent)))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [students, classroomId]);

  const wanted = params.get("assignment");
  const current = useMemo(
    () => (groups || []).find((g) => g.id === wanted) || (groups || [])[0],
    [groups, wanted]
  );

  useEffect(() => {
    if (!current) return undefined;
    let active = true;
    setSummary(null);
    api
      .assignmentSummary(classroomId, current.id)
      .then((d) => active && setSummary(d))
      .catch(() => active && setSummary(null));
    return () => {
      active = false;
    };
  }, [classroomId, current]);

  // the picker, grouped by module in the order the modules first appear (newest assignment first)
  const byModule = useMemo(() => {
    const out = new Map();
    for (const g of groups || []) {
      const m = info[g.id]?.module || NO_MODULE;
      if (!out.has(m)) out.set(m, []);
      out.get(m).push(g);
    }
    return [...out];
  }, [groups, info]);

  const a = summary?.assignment;
  const due = a?.due_at || info[current?.id]?.due_at;
  const focusNames = (summary?.skills || []).filter((s) => s.focus).map(skillLabel);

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
                  {byModule.map(([module, list]) => (
                    <optgroup key={module} label={module}>
                      {list.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.title} ({formatDate(g.date)})
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
            </div>

            <header className="card stack">
              <h3 className="section-title">{current.title}</h3>
              <p className="tag-row">
                {a?.submission_type && <span className="tag">{TYPE[a.submission_type] || a.submission_type}</span>}
                {a?.module && <span className="tag">Unit: {a.module}</span>}
                {due && <span className="tag">Due {formatDate(due)}</span>}
                <span className="tag">First submitted {formatDate(current.date)}</span>
              </p>
              {focusNames.length > 0 && (
                <p className="small">
                  <strong>Focus skills:</strong> {focusNames.join(", ")}
                </p>
              )}
              {summary && (
                <div className="stat-row">
                  <StatCard label="Students reviewed" value={summary.students_reviewed} />
                  <StatCard
                    label="Students with a growth area"
                    value={`${summary.students_flagged} of ${summary.students_reviewed}`}
                    tone={summary.students_flagged ? "warn" : undefined}
                  />
                  <StatCard
                    label="Skills flagged"
                    value={current.skillGroups.length}
                    hint="a skill counts once across grade levels"
                  />
                </div>
              )}
            </header>

            {summary?.skills?.length > 0 && (
              <section className="card" aria-labelledby="assign-bars-title">
                <h4 id="assign-bars-title">How the class did on each skill</h4>
                <p className="small muted">
                  Each bar is the {summary.students_reviewed} students whose work was reviewed. Hover a bar for the
                  numbers.
                </p>
                <SkillBars skills={summary.skills} reviewed={summary.students_reviewed} />
              </section>
            )}

            <PageGuide>
              Students with nothing flagged on this assignment aren't listed. Click a student to see what was flagged.
            </PageGuide>
            <div className="stack">
              <section className="card" aria-labelledby="assign-skills-title">
                <h4 id="assign-skills-title">Most-flagged skills</h4>
                <ul className="plain-list">
                  {current.skillGroups.slice(0, 5).map((s) => (
                    <li key={s.name} className="row-between">
                      <span className="skill-name compact">
                        <span className="skill-title">{s.name}</span>
                        {s.grades.length > 0 && <span className="skill-grade">Gr {s.grades.join(", ")}</span>}
                      </span>
                      <span className="muted small">
                        {s.students} {s.students === 1 ? "student" : "students"}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>

              <div className="table-box">
                <table>
                  <thead>
                    <tr>
                      <th>Student</th>
                      <th className="num" title="A skill counts once across grade levels">
                        Skills flagged on this assignment
                      </th>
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
                        <td className="num">{s.skills}</td>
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
