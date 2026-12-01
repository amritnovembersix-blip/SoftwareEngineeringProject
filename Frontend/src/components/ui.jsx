/**
 * Small pieces used on many pages: loading/error states, status and level chips,
 * confidence badges, trend arrows, tabs and stat cards.
 *
 * Rules from the handoff: no scores or percentages for students; show levels
 * (Meets, Approaching, Developing, Beginning) and counts. Words come from the backend's
 * *_label fields (which read Justin's display_label table); the fallbacks here are only
 * used when a label is missing.
 */
import { Link, NavLink } from "react-router-dom";
import { shortId } from "../api.js";

// ---------- loading / errors ----------

export function Status({ loading, error, children }) {
  if (error) {
    if (error.status === 404 && error.pendingEndpoint) {
      return <PendingBackend endpoint={error.pendingEndpoint} />;
    }
    return (
      <p className="notice error" role="alert">
        {error.message || String(error)}
      </p>
    );
  }
  if (loading) {
    return (
      <p className="notice" role="status">
        <span className="spinner" aria-hidden="true" /> Loading…
      </p>
    );
  }
  return children;
}

/** Shown when a page needs an endpoint the backend doesn't have yet. */
export function PendingBackend({ endpoint, children }) {
  return (
    <div className="pending-backend" role="status">
      <strong>Waiting on the backend.</strong>{" "}
      This screen is built, but the backend doesn't have <code>{endpoint}</code> yet.
      {children && <div className="small muted">{children}</div>}
    </div>
  );
}

export function EmptyState({ title, children }) {
  return (
    <div className="empty-state">
      <strong>{title}</strong>
      {children && <p className="muted">{children}</p>}
    </div>
  );
}

// ---------- chips and badges ----------

const LEVEL_FALLBACK = ["Meets", "Approaching", "Developing", "Beginning"];

/** What each level means, in plain words (index = level 0-3). Shown as tooltips and in legends. */
export const LEVEL_HELP = [
  "Meets the standard at this grade level",
  "Almost there: small slips",
  "Needs support: the skill is only partly there",
  "Needs a lot of support: the skill is mostly missing",
];

/** Level 0-3 (0 Meets ... 3 Beginning). */
export function LevelChip({ level, label }) {
  if (level === null || level === undefined) {
    return <span className="lvl lvl-none">—</span>;
  }
  return (
    <span className={`lvl lvl-${level}`} title={LEVEL_HELP[level]}>
      {label || LEVEL_FALLBACK[level] || level}
    </span>
  );
}

const SUPPORT_TO_LEVEL = { approaching: 1, developing: 2, beginning: 3 };

export function SupportChip({ supportLevel, label }) {
  if (!supportLevel) return null;
  return <LevelChip level={SUPPORT_TO_LEVEL[supportLevel]} label={label} />;
}

const STATUS_FALLBACK = {
  needs_attention: "Needs attention",
  emerging: "Emerging",
  too_little_evidence: "Not enough work yet",
  secure: "Secure",
};

/** What each skill status means, in plain words. Shown as tooltips and in the status legend. */
export const STATUS_HELP = {
  needs_attention: "Struggling: needed support (Developing or Beginning) on 2 of their last 3 pieces of work",
  emerging: "Getting there: not struggling, but not consistently strong yet",
  secure: "Has it: met the standard on 2 of their last 3 pieces of work",
  too_little_evidence: "Not enough reviewed work yet to tell (fewer than 2 pieces)",
};

export function ConceptStatus({ status, label }) {
  if (!status) return <span className="muted">—</span>;
  // "Too little evidence" reads as jargon; every screen says "Not enough work yet" instead.
  const text = status === "too_little_evidence" ? STATUS_FALLBACK[status] : label || STATUS_FALLBACK[status] || status;
  return (
    <span className={`cstatus cstatus-${status}`} title={STATUS_HELP[status]}>
      {text}
    </span>
  );
}

/** A one-line key to the four skill statuses. */
export function StatusLegend() {
  return (
    <dl className="status-legend">
      {["needs_attention", "emerging", "secure", "too_little_evidence"].map((st) => (
        <div key={st}>
          <dt><ConceptStatus status={st} /></dt>
          <dd>{STATUS_HELP[st].split(":")[0]}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Confidence is shown as a word (High / Medium / Low), never a percentage. */
export function ConfidenceBadge({ label }) {
  if (!label) return null;
  return (
    <span className={`conf conf-${label.toLowerCase()}`} title="How sure the AI reviewer is about this">
      {label} confidence
    </span>
  );
}

const TREND = {
  improving: { icon: "↗", text: "Getting better" },
  steady: { icon: "→", text: "Same" },
  declining: { icon: "↘", text: "Getting worse" },
  unclear: { icon: "·", text: "Too early to tell" },
};

export function TrendArrow({ trend, showText = true }) {
  const t = TREND[trend];
  if (!t) return <span className="muted">—</span>;
  return (
    <span className={`trend trend-${trend}`} title={t.text}>
      <span aria-hidden="true">{t.icon}</span>
      {showText ? ` ${t.text}` : <span className="visually-hidden">{t.text}</span>}
    </span>
  );
}

/** "9-10.W.3.A" -> "9–10"; null when the code doesn't start with a grade. */
export function gradeOf(code) {
  const g = String(code || "").split(".")[0];
  return /^\d/.test(g) ? g.replace("-", "–") : null;
}

/**
 * A skill as a teacher reads it: the name first, then the grade level in words. The standard
 * code (e.g. 9-10.W.3.A) is kept in the tooltip; `showCode` also prints it, small and muted.
 * `compact` is for tight spots (chips, grid headers): "Revise and Edit · Gr 8".
 */
export function SkillName({ code, name, strand, compact = false, showCode = false }) {
  const g = gradeOf(code);
  return (
    <span className={`skill-name${compact ? " compact" : ""}`} title={code ? `Standard ${code}` : undefined}>
      <span className="skill-title">{name || code}</span>
      {g && <span className="skill-grade">{compact ? `Gr ${g}` : `Grade ${g} level`}</span>}
      {!compact && strand && <span className="skill-strand">{strand}</span>}
      {showCode && code && (
        // the code opens the standards page on that standard
        <Link className="skill-code" to={`/standards?q=${encodeURIComponent(code)}`} onClick={(e) => e.stopPropagation()}>
          {code}
        </Link>
      )}
    </span>
  );
}

/** One plain sentence under a page or tab title: what this screen shows and what to do with it. */
export function PageGuide({ children }) {
  return (
    <p className="page-guide">
      <span className="page-guide-icon" aria-hidden="true">i</span>
      <span>{children}</span>
    </p>
  );
}

/**
 * Says plainly where a class's results came from, so nobody mistakes practice data for real AI
 * reviews. `source` is the backend's classroom review_source: "demo", "test_model", "ai" or null.
 */
export function DataSourceBanner({ source }) {
  if (source === "demo") {
    return (
      <div className="source-banner source-demo" role="note">
        <strong>Practice data.</strong> These students and essays are made up for testing, and these results were
        filled in from an answer key to show what the app looks like: no AI read these essays, so the AI's comments
        are placeholders that start with "Demo data". To see real AI reviews, open <Link to="/classrooms/classroom_1.01/students">Classroom 1.01</Link>{" "}
        and click <strong>Review class</strong>. <Link to="/help">How SASS works →</Link>
      </div>
    );
  }
  if (source === "test_model") {
    return (
      <div className="source-banner source-test" role="note">
        <strong>Test model.</strong> These reviews came from the AI service's built-in test model, not a real AI, so
        the comments are placeholders. Set up Gemini in <code>AgenticAI/.env</code> and review the class again for
        real results. <Link to="/help">How SASS works →</Link>
      </div>
    );
  }
  return null;
}

/** "Why are there grade 3 skills in a grade 9 class?", answered where those skills show up. */
export function WhyEarlierGrades() {
  return (
    <details className="why-grades">
      <summary>Why are there grade 3–8 skills in a grade 9 class?</summary>
      <p>
        The AI checks each skill at the class's grade first. If the student isn't there yet, it checks the same
        skill at the grade below, and keeps going down until it finds the level the student is at. So "Revise and
        Edit, Grade 7 level" for a grade 9 student means they haven't reached grade 7 on that skill yet. Grades 3–5
        are also checked one by one, because gaps there (like grammar) often cause problems higher up.
      </p>
    </details>
  );
}

export function CodeTag({ children, title }) {
  return (
    <span className="code-tag" title={title}>
      {children}
    </span>
  );
}

// ---------- layout pieces ----------

export function StatCard({ label, value, hint, tone }) {
  return (
    <div className={`stat-card ${tone ? `stat-${tone}` : ""}`}>
      <span className="stat-label">{label}</span>
      <strong className="stat-value">{value ?? "—"}</strong>
      {hint && <span className="stat-hint">{hint}</span>}
    </div>
  );
}

/** Tabs that are links, so each tab has its own URL. tabs = [{to, label, count, end}] */
export function TabNav({ tabs, label }) {
  return (
    <nav className="tabnav" aria-label={label}>
      {tabs.map((t) => (
        <NavLink
          key={t.to}
          to={t.to}
          end={t.end}
          className={({ isActive }) => `tab ${isActive ? "active" : ""}`}
        >
          {t.label}
          {t.count ? <span className="tab-count">{t.count}</span> : null}
        </NavLink>
      ))}
    </nav>
  );
}

/** Buttons that act like tabs within a page (no URL change). */
export function Segmented({ options, value, onChange, label }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          className={value === o.value ? "active" : ""}
          onClick={() => onChange(o.value)}
        >
          {o.label}
          {o.count !== undefined && <span className="chip-count">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

/** A student's page; with `assignmentId`, opens their findings for that assignment. */
export const studentPath = (classroomId, studentId, { assignmentId } = {}) =>
  `/classrooms/${encodeURIComponent(classroomId)}/students/${encodeURIComponent(studentId)}` +
  (assignmentId ? `/findings?assignment=${encodeURIComponent(assignmentId)}` : "");

export const classPath = (classroomId, tab = "") =>
  `/classrooms/${encodeURIComponent(classroomId)}${tab ? `/${tab}` : ""}`;

/** Students are anonymous IDs (no names are stored). Shown as "Student 19b1d6b3". */
export function StudentLink({ classroomId, studentId, bare = false }) {
  return (
    <Link
      className="student-link"
      to={studentPath(classroomId, studentId)}
      title="Anonymous student ID (names are never stored). Click to open this student."
    >
      {!bare && <span className="student-link-word">Student </span>}
      <span className="mono">{shortId(studentId)}</span>
    </Link>
  );
}