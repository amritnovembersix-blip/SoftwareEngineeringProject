import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import SkillHistory from "../../components/SkillHistory.jsx";
import { Legend } from "../../components/charts.jsx";
import { EmptyState, LEVEL_HELP, PageGuide, Segmented, Status, StudentLink, classPath, gradeOf } from "../../components/ui.jsx";
import { strandsOf, summarizeConcepts } from "./summarize.js";

const MAX_COLUMNS = 24;
const SHORT = ["M", "A", "D", "B"]; // Meets, Approaching, Developing, Beginning
const LEGEND = {
  meets: "M = Meets: at grade level",
  approaching: "A = Approaching: almost there",
  developing: "D = Developing: needs support",
  beginning: "B = Beginning: needs a lot of support",
  too_little_evidence: "Blank = not enough work yet",
};

const MAX_NAME = 18; // characters of the skill name in a column header

/** Full name for hover text and cells: "Revise and Edit · Gr 8". */
const columnLabel = (c) => {
  const g = gradeOf(c.concept_code);
  return `${c.concept_name || c.concept_code}${g ? ` · Gr ${g}` : ""}`;
};

/** Column header text, kept short: "Revise and Edit · 8", "Use Precise Langua… · 9–10". */
export const shortLabel = (c) => {
  const name = c.concept_name || c.concept_code;
  const g = gradeOf(c.concept_code);
  const cut = name.length > MAX_NAME ? `${name.slice(0, MAX_NAME).trimEnd()}…` : name;
  return `${cut}${g ? ` · ${g}` : ""}`;
};

/** Hover text for a column header: full name, grade, code and how many are struggling. */
const columnTitle = (c) => {
  const g = gradeOf(c.concept_code);
  const n = c.counts.needs_attention;
  return [
    c.concept_name || c.concept_code,
    g ? `Grade ${g} level · ${c.strand || ""}`.trim() : c.strand,
    `Standard ${c.concept_code}`,
    c.concept_description ? c.concept_description.trim() : null,
    n ? `${n} ${n === 1 ? "student" : "students"} struggling` : null,
  ]
    .filter(Boolean)
    .join("\n");
};

// Students (rows) x skills (columns); each cell is the student's current level on that skill.
export default function SkillsGridTab({ ctx }) {
  const { classroomId, concepts } = ctx;
  const [strand, setStrand] = useState("all");
  const [onlyGaps, setOnlyGaps] = useState(true);
  const [showAll, setShowAll] = useState(false);
  const [picked, setPicked] = useState(null); // { studentId, concept }: the square clicked

  const summary = useMemo(
    () => (concepts.byStudent ? summarizeConcepts(concepts.byStudent) : null),
    [concepts.byStudent]
  );

  const columns = useMemo(() => {
    if (!summary) return [];
    return summary.concepts
      .filter((c) => strand === "all" || c.strand === strand)
      .filter((c) => !onlyGaps || c.counts.needs_attention > 0)
      .sort(
        (a, b) =>
          b.counts.needs_attention - a.counts.needs_attention ||
          b.counts.emerging - a.counts.emerging ||
          a.concept_code.localeCompare(b.concept_code)
      );
  }, [summary, strand, onlyGaps]);

  const shown = showAll ? columns : columns.slice(0, MAX_COLUMNS);

  const rows = useMemo(() => {
    if (!concepts.byStudent) return [];
    return Object.entries(concepts.byStudent)
      .filter(([, list]) => list.length > 0)
      .map(([id, list]) => ({
        id,
        byCode: Object.fromEntries(list.map((c) => [c.concept_code, c])),
        gaps: list.filter((c) => c.status === "needs_attention").length,
      }))
      .sort((a, b) => b.gaps - a.gaps || a.id.localeCompare(b.id));
  }, [concepts.byStudent]);

  return (
    <Status loading={!summary && !concepts.error} error={concepts.error}>
      {summary && rows.length === 0 && (
        <EmptyState title="No reviewed work yet">The grid fills in once the class analysis has run.</EmptyState>
      )}
      {summary && rows.length > 0 && (
        <section className="card">
          <PageGuide>
            Every student (rows) against every skill (columns). Each square is the student's latest level on that
            skill. A <strong>thick border</strong> means they're struggling with it. Read across a row to see one
            student; read down a column to see one skill across the class.
          </PageGuide>
          <div className="toolbar">
            <label className="field-inline">
              Area
              <select value={strand} onChange={(e) => setStrand(e.target.value)}>
                <option value="all">All areas</option>
                {strandsOf(summary.concepts).map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
            <Segmented
              label="Which skills"
              value={onlyGaps ? "gaps" : "all"}
              onChange={(v) => setOnlyGaps(v === "gaps")}
              options={[
                { value: "gaps", label: "Only skills someone is struggling with" },
                { value: "all", label: "Every skill" },
              ]}
            />
            <span className="small muted">
              {rows.length} students · {columns.length} skills · students who need the most help first
            </span>
          </div>
          <Legend legend={LEGEND} />
          <p className="small muted">
            Click a square to see that student's level on each assignment, a skill name to see the whole class on it,
            or a student to open their page.
          </p>
          {picked && (
            <SkillHistory
              classroomId={classroomId}
              studentId={picked.studentId}
              concept={picked.concept}
              onClose={() => setPicked(null)}
            />
          )}

          {columns.length === 0 ? (
            <p className="notice">No skills match. Try "Every skill" or another area.</p>
          ) : (
            <div className="grid-scroll">
              <table className="skill-grid">
                <thead>
                  <tr>
                    <th className="sticky-col">Student</th>
                    {shown.map((c) => (
                      <th key={c.concept_code} className="rot" title={columnTitle(c)}>
                        <Link to={classPath(classroomId, `skills/${encodeURIComponent(c.concept_code)}`)}>
                          <span>{shortLabel(c)}</span>
                        </Link>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id}>
                      <th className="sticky-col" scope="row">
                        <StudentLink classroomId={classroomId} studentId={r.id} bare />
                      </th>
                      {shown.map((c) => {
                        const cell = r.byCode[c.concept_code];
                        if (!cell || cell.status === "too_little_evidence") {
                          return (
                            <td key={c.concept_code} className="cell lvl-bg-none" title="Not enough work yet to tell">
                              <span className="visually-hidden">Not enough work yet</span>
                            </td>
                          );
                        }
                        const lvl = cell.current_level;
                        return (
                          <td
                            key={c.concept_code}
                            className={`cell lvl-bg-${lvl} ${cell.status === "needs_attention" ? "cell-attn" : ""}`}
                            title={`${columnLabel(c)}: ${cell.level_label} (${LEVEL_HELP[lvl] || ""})${
                              cell.status === "needs_attention" ? " · struggling" : ""
                            }`}
                          >
                            <button
                              type="button"
                              className="cell-button"
                              aria-label={`${columnLabel(c)}: ${cell.level_label}, student ${r.id.slice(0, 8)}`}
                              aria-pressed={picked?.studentId === r.id && picked?.concept.concept_code === c.concept_code}
                              onClick={() => setPicked({ studentId: r.id, concept: c })}
                            >
                              {SHORT[lvl] ?? lvl}
                            </button>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <th className="sticky-col small">Students struggling</th>
                    {shown.map((c) => (
                      <td key={c.concept_code} className="num small strong">
                        {c.counts.needs_attention || ""}
                      </td>
                    ))}
                  </tr>
                </tfoot>
              </table>
            </div>
          )}

          {columns.length > MAX_COLUMNS && (
            <button type="button" className="btn btn-sm" onClick={() => setShowAll((s) => !s)}>
              {showAll ? `Show the first ${MAX_COLUMNS} skills` : `Show all ${columns.length} skills`}
            </button>
          )}
        </section>
      )}
    </Status>
  );
}