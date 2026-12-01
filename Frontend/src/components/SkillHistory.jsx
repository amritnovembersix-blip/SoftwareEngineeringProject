import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatWeek, shortId } from "../api.js";
import { LevelChip, gradeOf, studentPath } from "./ui.jsx";

/** The student's findings for one assignment, opened on one skill. */
export const findingsLink = (classroomId, studentId, assignmentId, skillName) =>
  `${studentPath(classroomId, studentId, { assignmentId })}&skill=${encodeURIComponent(skillName)}`;

/**
 * One student's level on one skill for each piece of work (GET /students/{id}/concept-history),
 * each linking to what the AI flagged on that assignment. Shown under the skill grid.
 */
export default function SkillHistory({ classroomId, studentId, concept, onClose }) {
  const [points, setPoints] = useState(null);
  const [error, setError] = useState(null);
  const name = concept.concept_name || concept.concept_code;
  const grade = gradeOf(concept.concept_code);

  useEffect(() => {
    let active = true;
    setPoints(null);
    setError(null);
    api
      .conceptHistory(studentId, { classroomId, conceptCode: concept.concept_code })
      .then((rows) => active && setPoints((rows || []).find((r) => r.concept_code === concept.concept_code)?.points || []))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [classroomId, studentId, concept.concept_code]);

  const title = `Student ${shortId(studentId)} · ${name}${grade ? ` · Gr ${grade}` : ""}`;
  return (
    <section className="card skill-history" aria-label={title}>
      <div className="row-between wrap">
        <h3 className="section-title">{title}</h3>
        {onClose && (
          <button type="button" className="btn btn-sm" onClick={onClose}>
            Close
          </button>
        )}
      </div>
      {error && <p className="small muted">Couldn't load this skill's history.</p>}
      {!points && !error && <p className="small muted">Loading…</p>}
      {points && points.length === 0 && <p className="small muted">No reviewed work shows this skill yet.</p>}
      {points && points.length > 0 && (
        <ol className="points-list">
          {points.map((pt) => (
            <li key={pt.submission_id}>
              <span className="small muted">Week of {formatWeek(pt.week_start)}</span>
              <Link to={findingsLink(classroomId, studentId, pt.assignment_id, name)}>{pt.assignment_title}</Link>
              <LevelChip level={pt.level} label={pt.level_label} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
