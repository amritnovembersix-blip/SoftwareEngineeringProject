import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  EmptyState,
  PageGuide,
  SkillName,
  StatCard,
  Status,
  StudentLink,
  WhyEarlierGrades,
  classPath,
  gradeOf,
} from "../../components/ui.jsx";
import ConceptStandard from "../../components/ConceptStandard.jsx";
import { summarizeConcepts } from "./summarize.js";

const TOP_GAPS = 5;
const SKILLS_SHOWN = 6; // per student, before "+N more"

/**
 * A student's skills grouped by name, so "Revise and Edit" at grades 6, 7, 8 and 9-10 is one chip:
 * [{ name, grades: ["6", "7", "8", "9–10"], codes: [...] }], in the order the skills first appear.
 */
export function groupSkills(concepts) {
  const byName = new Map();
  for (const c of concepts) {
    const name = c.concept_name || c.concept_code;
    if (!byName.has(name)) byName.set(name, { name, grades: [], codes: [] });
    const g = byName.get(name);
    const grade = gradeOf(c.concept_code);
    if (grade && !g.grades.includes(grade)) g.grades.push(grade);
    g.codes.push(c.concept_code);
  }
  const order = (x) => parseInt(x, 10) || 0;
  for (const g of byName.values()) g.grades.sort((a, b) => order(a) - order(b));
  return [...byName.values()];
}

// The class landing page: "what do I reteach, and to whom?"
export default function OverviewTab({ ctx }) {
  const { classroomId, classroom, concepts } = ctx;
  const [expanded, setExpanded] = useState(() => new Set()); // students whose full skill list is open
  const toggleExpanded = (id) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const summary = useMemo(
    () => (concepts.byStudent ? summarizeConcepts(concepts.byStudent) : null),
    [concepts.byStudent]
  );

  return (
    <Status loading={!summary && !concepts.error} error={concepts.error}>
      {summary && (
        <div className="stack-lg">
          <PageGuide>
            The big picture for this class: which skills the most students are struggling with, what the class does
            well, and who needs help. Click a student to see their details.
          </PageGuide>
          <section className="stat-row" aria-label="Class totals">
            <StatCard
              label="Students with reviewed work"
              value={`${summary.studentsWithEvidence} of ${classroom.student_count}`}
            />
            <StatCard
              label="Students struggling with a skill"
              value={`${summary.studentsNeedingAttention.length} of ${summary.studentsWithEvidence}`}
              tone={summary.studentsNeedingAttention.length ? "warn" : undefined}
            />
          </section>

          {summary.studentsWithEvidence === 0 ? (
            <EmptyState title="No reviewed work yet">
              Go to the <Link to={classPath(classroomId, "students")}>Students</Link> tab and click{" "}
              <strong>Review class</strong>. Once the AI has reviewed the essays and the class analysis has run, this
              page shows which skills students are struggling with.
            </EmptyState>
          ) : (
            <>
              <section className="card" aria-labelledby="gaps-title">
                <div className="row-between wrap">
                  <h2 id="gaps-title" className="section-title">What to reteach first</h2>
                  <Link to={classPath(classroomId, "skills")} className="small">
                    See every student and skill →
                  </Link>
                </div>
                <p className="small muted">
                  The skills the most students are struggling with: they needed support on 2 of their last 3 pieces of
                  work. The same skill can appear at several grade levels.
                </p>
                <WhyEarlierGrades />
                {summary.gaps.length === 0 ? (
                  <p className="notice">No student needs attention on any skill right now.</p>
                ) : (
                  <ol className="gap-list">
                    {summary.gaps.slice(0, TOP_GAPS).map((g) => (
                      <li key={g.concept_code} className="gap-item">
                        <div className="gap-head">
                          <SkillName code={g.concept_code} name={g.concept_name || g.skill_code} strand={g.strand} />
                        </div>
                        <ConceptStandard description={g.concept_description} parts={g.parts} />
                        <p className="gap-count">
                          <strong>
                            {g.counts.needs_attention} of {summary.studentsWithEvidence}
                          </strong>{" "}
                          students are struggling
                          {g.trends.declining > 0 && (
                            <span className="trend trend-declining"> · {g.trends.declining} getting worse</span>
                          )}
                          {g.trends.improving > 0 && (
                            <span className="trend trend-improving"> · {g.trends.improving} getting better</span>
                          )}
                        </p>
                        <div className="student-chips">
                          {g.students.needs_attention.map((id) => (
                            <StudentLink key={id} classroomId={classroomId} studentId={id} bare />
                          ))}
                        </div>
                      </li>
                    ))}
                  </ol>
                )}
              </section>

              <section className="card" aria-labelledby="strengths-title">
                <h2 id="strengths-title" className="section-title">What the class does well</h2>
                <p className="small muted">Skills the most students have down (Secure).</p>
                {summary.strengths.length === 0 ? (
                  <p className="small muted">No skill is secure for any student yet.</p>
                ) : (
                  <ul className="plain-list">
                    {summary.strengths.slice(0, 5).map((s) => (
                      <li key={s.concept_code}>
                        <SkillName code={s.concept_code} name={s.concept_name} />{" "}
                        <span className="muted small">
                          · {s.counts.secure} of {summary.studentsWithEvidence} students
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="card" aria-labelledby="alerts-title">
                <h2 id="alerts-title" className="section-title">Who needs help</h2>
                {summary.studentsNeedingAttention.length === 0 ? (
                  <p className="small muted">Nobody right now.</p>
                ) : (
                  <div className="table-box">
                    <table>
                      <thead>
                        <tr>
                          <th>Student</th>
                          <th className="num">Skills they're struggling with</th>
                          <th>Which skills</th>
                        </tr>
                      </thead>
                      <tbody>
                        {summary.studentsNeedingAttention.map((s) => {
                          const open = expanded.has(s.student_id);
                          const groups = groupSkills(s.concepts);
                          const extra = groups.length - SKILLS_SHOWN;
                          return (
                            <tr key={s.student_id}>
                              <td>
                                <StudentLink classroomId={classroomId} studentId={s.student_id} />
                              </td>
                              <td className="num" title={`${s.concepts.length} standards across grade levels`}>
                                {groups.length}
                              </td>
                              <td>
                                <div className="code-row">
                                  {(open ? groups : groups.slice(0, SKILLS_SHOWN)).map((g) => (
                                    <span key={g.name} className="skill-chip" title={`Standards ${g.codes.join(", ")}`}>
                                      <span className="skill-name compact">
                                        <span className="skill-title">{g.name}</span>
                                        {g.grades.length > 0 && (
                                          <span className="skill-grade">Gr {g.grades.join(", ")}</span>
                                        )}
                                      </span>
                                    </span>
                                  ))}
                                  {extra > 0 && (
                                    <button
                                      type="button"
                                      className="btn-link-inline small"
                                      aria-expanded={open}
                                      onClick={() => toggleExpanded(s.student_id)}
                                    >
                                      {open ? "Show less" : `+${extra} more`}
                                    </button>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      )}
    </Status>
  );
}