import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, formatWeek } from "../../api.js";
import ConceptStandard from "../../components/ConceptStandard.jsx";
import { findingsLink } from "../../components/SkillHistory.jsx";
import { ConceptStatus, EmptyState, LevelChip, Status, StudentLink, classPath, gradeOf } from "../../components/ui.jsx";

const STATUS_ORDER = { needs_attention: 0, emerging: 1, too_little_evidence: 2, secure: 3 };

/**
 * One skill across the class: every student (rows) against every assignment that showed the skill
 * (columns, oldest first). Each square is that piece of work's level and opens what the AI flagged.
 * GET /students/{id}/concept-history?concept_code= per student.
 */
export default function SkillPage({ ctx }) {
  const { classroomId, concepts } = ctx;
  const conceptCode = decodeURIComponent(useParams().conceptCode || "");
  const [history, setHistory] = useState(null);
  const [error, setError] = useState(null);

  // students who have this skill at all, struggling first
  const students = useMemo(() => {
    const out = [];
    for (const [id, list] of Object.entries(concepts.byStudent || {})) {
      const c = (list || []).find((x) => x.concept_code === conceptCode);
      if (c) out.push({ id, concept: c });
    }
    return out.sort(
      (a, b) => (STATUS_ORDER[a.concept.status] ?? 9) - (STATUS_ORDER[b.concept.status] ?? 9) || a.id.localeCompare(b.id)
    );
  }, [concepts.byStudent, conceptCode]);
  const meta = students[0]?.concept;

  useEffect(() => {
    if (!students.length) return undefined;
    let active = true;
    setHistory(null);
    Promise.allSettled(students.map((s) => api.conceptHistory(s.id, { classroomId, conceptCode })))
      .then((results) => {
        if (!active) return;
        const map = {};
        results.forEach((r, i) => {
          const row = r.status === "fulfilled" ? (r.value || []).find((x) => x.concept_code === conceptCode) : null;
          map[students[i].id] = row?.points || [];
        });
        setHistory(map);
      })
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [students, classroomId, conceptCode]);

  // every assignment that showed the skill, oldest first
  const assignments = useMemo(() => {
    const seen = new Map();
    for (const pts of Object.values(history || {})) {
      for (const p of pts) {
        if (!seen.has(p.assignment_id)) seen.set(p.assignment_id, { id: p.assignment_id, title: p.assignment_title, week: p.week_start });
      }
    }
    return [...seen.values()].sort((a, b) => String(a.week).localeCompare(String(b.week)));
  }, [history]);

  const name = meta?.concept_name || conceptCode;
  const grade = gradeOf(conceptCode);

  return (
    <section className="stack" aria-labelledby="skill-page-title">
      <Link to={classPath(classroomId, "skills")} className="small">
        ← Back to the skill grid
      </Link>
      <header className="card stack-sm">
        <h2 id="skill-page-title" className="section-title">
          {name}
          {grade && <span className="skill-grade"> Grade {grade} level</span>}
        </h2>
        <p className="small muted">Standard {conceptCode}</p>
        <ConceptStandard description={meta?.concept_description} parts={meta?.parts} />
      </header>

      {!concepts.byStudent ? (
        <p className="small muted">Loading…</p>
      ) : students.length === 0 ? (
        <EmptyState title="No student has this skill yet">It appears once reviewed work shows it.</EmptyState>
      ) : (
        <Status loading={!history && !error} error={error}>
          {history && (
            <div className="table-box">
              <table className="skill-matrix">
                <thead>
                  <tr>
                    <th>Student</th>
                    <th>Status</th>
                    {assignments.map((a) => (
                      <th key={a.id} className="small" title={`Week of ${formatWeek(a.week)}`}>
                        {a.title}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {students.map((s) => {
                    const byAssignment = Object.fromEntries((history[s.id] || []).map((p) => [p.assignment_id, p]));
                    return (
                      <tr key={s.id}>
                        <td>
                          <StudentLink classroomId={classroomId} studentId={s.id} bare />
                        </td>
                        <td>
                          <ConceptStatus status={s.concept.status} label={s.concept.status_label} />
                        </td>
                        {assignments.map((a) => {
                          const p = byAssignment[a.id];
                          return (
                            <td key={a.id}>
                              {p ? (
                                <Link to={findingsLink(classroomId, s.id, a.id, name)} aria-label={`${a.title}: ${p.level_label}`}>
                                  <LevelChip level={p.level} label={p.level_label} />
                                </Link>
                              ) : (
                                <span className="muted small">—</span>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Status>
      )}
    </section>
  );
}
