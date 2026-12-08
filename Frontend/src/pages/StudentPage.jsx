import { useEffect, useMemo, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { api, formatDate, formatWeek, getUser, shortId } from "../api.js";
import { Sparkline, StrandRadar } from "../components/charts.jsx";
import { StandardDetail } from "../components/FindingCard.jsx";
import {
  ConceptStatus,
  ConfidenceBadge,
  DataSourceBanner,
  EmptyState,
  LevelChip,
  PageGuide,
  Segmented,
  SkillName,
  StatCard,
  Status,
  StatusLegend,
  TabNav,
  TrendArrow,
  WhyEarlierGrades,
  classPath,
  gradeOf,
  studentPath,
} from "../components/ui.jsx";
import ConceptStandard from "../components/ConceptStandard.jsx";
import FindingsTab from "./FindingsTab.jsx";
import MeetingsCard from "../components/MeetingsCard.jsx";
import PeerTutoringCard from "../components/PeerTutoringCard.jsx";

import AiSummaryTab from "./AiSummaryTab.jsx";

const basisText = (basis) => {
  const m = /^(\d+)\/(\d+)$/.exec(basis || "");
  return m ? `${m[1]} of last ${m[2]}` : basis || "—";
};

/**
 * One plain sentence about the student, e.g. "Needs help with Revise and Edit (grades 6, 7, 8 and 9–10).
 * Getting there on 36 skills; has 1 skill down." The same skill at several grade levels is named once.
 */
export function studentSummary(concepts) {
  const list = concepts?.concepts || [];
  const sum = concepts?.summary || {};
  const byName = new Map();
  for (const c of list.filter((c) => c.status === "needs_attention")) {
    const name = c.concept_name || c.concept_code;
    if (!byName.has(name)) byName.set(name, []);
    const g = gradeOf(c.concept_code);
    if (g) byName.get(name).push(g);
  }
  const join = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const help = [...byName.entries()].map(([name, grades]) =>
    grades.length ? `${name} (${grades.length === 1 ? "grade" : "grades"} ${join(grades)})` : name
  );
  const first = help.length
    ? `Needs help with ${join(help)}.`
    : "Isn't struggling with any skill right now.";
  const rest = [];
  if (sum.emerging) rest.push(`getting there on ${plural(sum.emerging, "skill", "skills")}`);
  if (sum.secure) rest.push(`has ${plural(sum.secure, "skill", "skills")} down`);
  return rest.length ? `${first} ${rest.join("; ").replace(/^./, (ch) => ch.toUpperCase())}.` : first;
}

// ---------- Skills tab: GET /students/{id}/concepts + /concept-history ----------

const STATUS_RANK = { needs_attention: 0, emerging: 1, secure: 2, too_little_evidence: 3 };
const gradeNum = (code) => parseInt(String(code || "").split(".")[0], 10) || 0;
const nameOf = (c) => c.concept_name || c.concept_code;

/**
 * Skills in the order the teacher picked: "help" (needs attention, then emerging, secure and not enough
 * work; within each, the lower level first), "grade" (lowest grade level first) or "name" (A to Z).
 */
export function sortSkills(list, by = "help") {
  const byName = (a, b) => nameOf(a).localeCompare(nameOf(b)) || a.concept_code.localeCompare(b.concept_code);
  const cmp = {
    help: (a, b) =>
      (STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9) ||
      (b.current_level ?? -1) - (a.current_level ?? -1) ||
      byName(a, b),
    grade: (a, b) => gradeNum(a.concept_code) - gradeNum(b.concept_code) || byName(a, b),
    name: byName,
  }[by] || byName;
  return [...list].sort(cmp);
}

function SkillsTab({ studentId, classroomId, concepts }) {
  const [history, setHistory] = useState(null);
  // Open on what needs attention first, when there is any (a student can have ~90 skills).
  const [status, setStatus] = useState(() => (concepts?.summary?.needs_attention ? "needs_attention" : "all"));
  const [strand, setStrand] = useState("");
  const [open, setOpen] = useState(null);
  const [sortBy, setSortBy] = useState("help");
  const [showNoData, setShowNoData] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .conceptHistory(studentId, { classroomId })
      .then((h) => active && setHistory(h))
      .catch(() => active && setHistory([]));
    return () => {
      active = false;
    };
  }, [studentId, classroomId]);

  const points = useMemo(
    () => Object.fromEntries((history || []).map((h) => [h.concept_code, h.points])),
    [history]
  );
  const list = concepts?.concepts || [];
  const strands = [...new Set(list.map((c) => c.strand).filter(Boolean))].sort();
  const matching = sortSkills(
    list.filter((c) => (status === "all" || c.status === status) && (!strand || c.strand === strand)),
    sortBy
  );
  // Under "All skills", the ones without enough work wait at the bottom behind a button.
  const noData = status === "all" ? matching.filter((c) => c.status === "too_little_evidence") : [];
  const shown = noData.length && !showNoData ? matching.filter((c) => c.status !== "too_little_evidence") : matching;
  const sum = concepts?.summary || {};

  if (!list.length) {
    return <EmptyState title="No skill data yet">This student's work hasn't been analysed in this class yet.</EmptyState>;
  }

  return (
    <section className="card">
      <div className="toolbar">
        <Segmented
          label="Filter by status"
          value={status}
          onChange={setStatus}
          options={[
            { value: "all", label: "All skills", count: list.length },
            { value: "needs_attention", label: "Needs attention", count: sum.needs_attention },
            { value: "emerging", label: "Emerging", count: sum.emerging },
            { value: "secure", label: "Secure", count: sum.secure },
            { value: "too_little_evidence", label: "Not enough work yet", count: sum.too_little_evidence },
          ]}
        />
        <label className="field-inline">
          Area
          <select value={strand} onChange={(e) => setStrand(e.target.value)}>
            <option value="">All areas (reading, writing, language)</option>
            {strands.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label className="field-inline">
          Sort
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
            <option value="help">Needs help first</option>
            <option value="grade">Grade level</option>
            <option value="name">Skill name</option>
          </select>
        </label>
      </div>

      <div className="table-box">
        <table>
          <thead>
            <tr>
              <th>Skill</th>
              <th>Status</th>
              <th title="The level on the most recent piece of work">Latest level</th>
              <th title="On how many recent pieces of work the student needed support">Needed support on</th>
              <th title="Is the student getting better, staying the same, or slipping?">Direction</th>
              <th title="One dot per piece of work, oldest on the left">Each piece of work</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((c) => {
              const p = points[c.concept_code];
              const isOpen = open === c.concept_code;
              return (
                <FragmentRow key={c.concept_code}>
                  <tr className="row-link" onClick={() => setOpen(isOpen ? null : c.concept_code)}>
                    <td>
                      <button
                        type="button"
                        className="btn-link-inline"
                        aria-expanded={isOpen}
                        title="Show each piece of work for this skill"
                      >
                        {isOpen ? "▾" : "▸"}
                      </button>{" "}
                      <SkillName code={c.concept_code} name={c.concept_name} strand={c.strand} />
                    </td>
                    <td>
                      <ConceptStatus status={c.status} label={c.status_label} />
                    </td>
                    <td>
                      <LevelChip level={c.current_level} label={c.level_label} />
                    </td>
                    <td className="small nowrap" title="Needed support (Developing or Beginning) on this many recent pieces of work">
                      {basisText(c.basis)}
                    </td>
                    <td>
                      <TrendArrow trend={c.trend} />
                    </td>
                    <td>{history ? <Sparkline points={p} /> : <span className="muted small">…</span>}</td>
                  </tr>
                  {isOpen && (
                    <tr className="detail-row">
                      <td colSpan={6}>
                        <p className="small strong">Missouri standard {c.concept_code}</p>
                        <ConceptStandard description={c.concept_description} parts={c.parts} />
                        {p && p.length ? (
                          <ol className="points-list">
                            {p.map((pt) => (
                              <li key={pt.submission_id}>
                                <span className="small muted">Week of {formatWeek(pt.week_start)}</span>
                                <span>{pt.assignment_title}</span>
                                <LevelChip level={pt.level} label={pt.level_label} />
                              </li>
                            ))}
                          </ol>
                        ) : (
                          <p className="small muted">No reviewed work shows this skill yet.</p>
                        )}
                      </td>
                    </tr>
                  )}
                </FragmentRow>
              );
            })}
            {shown.length === 0 && !noData.length && (
              <tr>
                <td colSpan={6} className="empty-row">
                  No skills match.
                </td>
              </tr>
            )}
            {noData.length > 0 && (
              <tr>
                <td colSpan={6}>
                  <button type="button" className="btn-link-inline small" onClick={() => setShowNoData((v) => !v)}>
                    {showNoData
                      ? "Hide the skills without enough work yet"
                      : `Show ${noData.length} ${noData.length === 1 ? "skill" : "skills"} without enough work yet`}
                  </button>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <StatusLegend />
      <p className="small muted">Click a skill to see the level on each piece of work.</p>
      <WhyEarlierGrades />
    </section>
  );
}

function FragmentRow({ children }) {
  return <>{children}</>;
}

// ---------- Findings tab: pages/FindingsTab.jsx ----------

export { groupFindings } from "./findings.js";

// ---------- Strengths tab: GET /students/{id}/strengths ----------

function StrengthsTab({ strengths }) {
  if (!strengths?.length) {
    return <EmptyState title="No strengths recorded yet">Things the student does well appear here as their work is reviewed.</EmptyState>;
  }
  const byAssignment = new Map();
  for (const s of strengths) {
    if (!byAssignment.has(s.assignment_id)) byAssignment.set(s.assignment_id, { title: s.assignment_title, date: s.submitted_at, items: [] });
    byAssignment.get(s.assignment_id).items.push(s);
  }
  return (
    <div className="stack">
      <PageGuide>Things the AI noticed this student does well, grouped by essay.</PageGuide>
      {[...byAssignment.entries()].map(([id, a]) => (
        <section key={id} className="card">
          <h3 className="section-title">
            {a.title} <span className="muted small">· {formatDate(a.date)}</span>
          </h3>
          <ul className="strength-list">
            {a.items.map((s) => (
              <li key={`${id}-${s.standard_code}`}>
                <div className="row wrap">
                  <SkillName code={s.standard_code} name={s.concept} strand={s.strand} />
                  <ConfidenceBadge label={s.confidence_label} />
                </div>
                <StandardDetail detail={s.standard_detail} />
                {s.strength_note && <p>{s.strength_note}</p>}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

// ---------- page ----------

/**
 * One student's page. A teacher or principal reaches it from a class; a student account
 * gets it as "My progress" with `studentMode`: no class breadcrumb, no previous/next, no class list call.
 */
export default function StudentPage({ studentId: sid, classroomId: cid, studentMode = false, basePath } = {}) {
  const params = useParams();
  const classroomId = cid ?? params.classroomId;
  const studentId = sid ?? params.studentId;
  const navigate = useNavigate();
  const [concepts, setConcepts] = useState(null);
  const [findings, setFindings] = useState(null);
  // keep a saved answer on the page without reloading every finding
  const answered = (id, saved) =>
    setFindings((prev) =>
      (prev || []).map((f) => (f.id === id ? { ...f, teacher_response: saved, is_draft: false } : f))
    );
  const [strengths, setStrengths] = useState(null);
  const [classroom, setClassroom] = useState(null);
  const [classmates, setClassmates] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    setConcepts(null);
    setFindings(null);
    setStrengths(null);
    setError(null);
    Promise.all([
      api.concepts(studentId, classroomId),
      api.findings(studentId, undefined, { classroomId }), // this class's work only
      api.strengths(studentId, undefined, { classroomId }),
    ])
      .then(([c, f, s]) => {
        if (!active) return;
        setConcepts(c);
        // Note: findings/strengths have no classroom filter yet, so a student in two of this
        // teacher's classes shows both classes' work here (docs/BACKEND_GAPS.md).
        setFindings(f);
        setStrengths(s);
      })
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [studentId, classroomId]);

  useEffect(() => {
    if (studentMode) return undefined; // the class list is teacher-only
    let active = true;
    Promise.all([api.classrooms(), api.students(classroomId)])
      .then(([rows, studs]) => {
        if (!active) return;
        setClassroom(rows.find((r) => r.id === classroomId) || null);
        setClassmates(studs.filter((s) => s.review_status === "succeeded").map((s) => s.student_id).sort());
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [classroomId, studentMode]);

  const index = classmates.indexOf(studentId);
  const prev = index > 0 ? classmates[index - 1] : null;
  const next = index >= 0 && index < classmates.length - 1 ? classmates[index + 1] : null;
  const base = basePath ?? studentPath(classroomId, studentId);
  const sum = concepts?.summary || {};
  const lastReviewed = findings?.length ? findings[0].submitted_at : null;

  return (
    <div className="page-wrap">
      {!studentMode && (
        <nav className="crumbs" aria-label="Breadcrumb">
          <Link to="/">Home</Link> <span aria-hidden="true">/</span>{" "}
          <Link to={classPath(classroomId)}>{classroom?.name || "Class"}</Link> <span aria-hidden="true">/</span>{" "}
          <span>Student {shortId(studentId)}</span>
        </nav>
      )}

      <header className="page-head row-between wrap">
        <div>
          {studentMode ? (
            <h1>My progress</h1>
          ) : (
            <h1>
              Student <span className="mono" title="Anonymous student ID: names are never stored">{shortId(studentId)}</span>
            </h1>
          )}
          <p className="muted small">
            {concepts?.as_of ? `Analysis as of ${formatDate(concepts.as_of)}` : ""}
            {lastReviewed ? ` · last work submitted ${formatDate(lastReviewed)}` : ""}
          </p>
        </div>
        {!studentMode && classmates.length > 1 && index >= 0 && (
          <nav className="pager" aria-label="Other students">
            <button type="button" className="btn btn-sm" disabled={!prev} onClick={() => navigate(studentPath(classroomId, prev))}>
              ← Previous
            </button>
            <span className="small muted">
              {index + 1} of {classmates.length}
            </span>
            <button type="button" className="btn btn-sm" disabled={!next} onClick={() => navigate(studentPath(classroomId, next))}>
              Next →
            </button>
          </nav>
        )}
      </header>

      <DataSourceBanner source={classroom?.review_source} />

      <Status loading={!concepts && !error} error={error}>
        {concepts && (
          <>
            <section className="card student-summary" aria-label="Student summary">
              <div className="student-summary-main">
                <p className="summary-sentence">{studentSummary(concepts)}</p>
                <div className="stat-row stat-row-compact">
                  <StatCard
                    label="Needs attention"
                    value={sum.needs_attention ?? 0}
                    hint="skills they're struggling with"
                    tone={sum.needs_attention ? "warn" : undefined}
                  />
                  <StatCard label="Emerging" value={sum.emerging ?? 0} hint="skills they're getting there on" />
                  <StatCard label="Secure" value={sum.secure ?? 0} hint="skills they have down" tone="ok" />
                </div>
              </div>
              <div className="student-summary-chart">
                <h2 className="small strong">Level by area</h2>
                <StrandRadar concepts={concepts.concepts} size={250} />
              </div>
            </section>

            <TabNav
              label="Student views"
              tabs={[
                { to: base, label: "Skills", end: true },
                { to: `${base}/findings`, label: "Flagged this term", count: findings?.length },
                { to: `${base}/strengths`, label: "Strengths", count: strengths?.length },
                { to: `${base}/ai-summary`, label: "AI summary" },
                ...(studentMode
                  ? []
                  : [
                      { to: `${base}/peer-tutoring`, label: "Peer tutoring" },
                      { to: `${base}/meetings`, label: "Meetings" },
                    ]),
              ]}
            />

            <Routes>
              <Route
                index
                element={
                  <SkillsTab
                    studentId={studentId}
                    classroomId={classroomId}
                    concepts={concepts}
                  />
                }
              />
              <Route
                path="findings"
                element={
                  <FindingsTab
                    findings={findings}
                    canRespond={!studentMode && getUser()?.role === "teacher"}
                    onAnswered={answered}
                  />
                }
              />
              <Route path="strengths" element={<StrengthsTab strengths={strengths} />} />
              <Route
                path="ai-summary"
                element={
                  <AiSummaryTab
                    studentId={studentId}
                    classroomId={classroomId}
                    studentMode={studentMode}
                    canComment={!studentMode && getUser()?.role === "teacher"}
                  />
                }
              />
              {!studentMode && (
                <Route
                  path="peer-tutoring"
                  element={
                    <PeerTutoringCard
                      classroomId={classroomId}
                      studentId={studentId}
                      canDecide={getUser()?.role === "teacher"}
                    />
                  }
                />
              )}
              {!studentMode && (
                <Route
                  path="meetings"
                  element={
                    <MeetingsCard
                      studentId={studentId}
                      classroomId={classroomId}
                      concepts={concepts.concepts}
                      canSchedule={getUser()?.role === "teacher"}
                    />
                  }
                />
              )}
              <Route path="*" element={<Navigate to={base} replace />} />
            </Routes>
          </>
        )}
      </Status>
    </div>
  );
}