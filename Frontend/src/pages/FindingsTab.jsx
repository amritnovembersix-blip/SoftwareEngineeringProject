import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, formatDate } from "../api.js";
import { fullStandard, sentenceCase } from "../components/FindingCard.jsx";
import { ConfidenceBadge, EmptyState, PageGuide, SkillName, SupportChip } from "../components/ui.jsx";
import { groupFindings, locationText, sortGroups } from "./findings.js";

// Plain words for the AI's pattern and skill-state tags.
const PATTERN = { consistent: "Happens throughout the essay", occasional: "Happens now and then" };
const SKILL_STATE = { missing: "Skill not used", misapplied: "Skill used, but not correctly" };
const STANCES = [
  ["agree", "Agree"],
  ["disagree", "Disagree"],
  ["dismiss", "Dismiss"],
];
const ANSWERED = { agree: "Teacher agreed", disagree: "Teacher disagreed", dismiss: "Teacher dismissed" };
const needsReason = (stance) => stance === "disagree" || stance === "dismiss";

/** The reason box and Save / Cancel shared by one finding's answer and a whole skill's answer. */
function ReasonForm({ stance, saving, error, onSave, onCancel, saveLabel = "Save" }) {
  const [reason, setReason] = useState("");
  const blocked = saving || (needsReason(stance) && !reason.trim());
  return (
    <div className="answer-form">
      <label className="field">
        <span className="small">
          {needsReason(stance) ? "Why? (required, the next class analysis counts this as met)" : "Note (optional)"}
        </span>
        <textarea
          rows={2}
          maxLength={500}
          value={reason}
          aria-label="Reason"
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      {error && <p className="error small">{error}</p>}
      <div className="row">
        <button type="button" className="btn btn-sm btn-primary" disabled={blocked} onClick={() => onSave(reason.trim())}>
          {saving ? "Saving…" : saveLabel}
        </button>
        <button type="button" className="btn btn-sm" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
    </div>
  );
}

const bodyFor = (stance, reason) => (reason ? { stance, reason } : { stance });

/** The teacher's latest answer, and (for the class's teacher) Agree / Disagree / Dismiss. */
function AnswerControls({ finding: f, canRespond, onAnswered }) {
  const [stance, setStance] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const answer = f.teacher_response;

  const save = async (reason) => {
    setSaving(true);
    setError(null);
    try {
      const saved = await api.respondToFinding(f.id, bodyFor(stance, reason));
      onAnswered?.(f.id, saved);
      setStance(null);
    } catch (e) {
      setError(e.message || "Couldn't save the answer.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="answer">
      {answer && (
        <p className={`small stance-text stance-${answer.stance}`}>
          <strong>{ANSWERED[answer.stance] || answer.stance_label}</strong>
          {answer.reason && <>: {answer.reason}</>}
        </p>
      )}
      {canRespond && !stance && (
        <div className="row answer-buttons">
          {STANCES.map(([value, label]) => (
            <button key={value} type="button" className="btn btn-sm" onClick={() => setStance(value)}>
              {label}
            </button>
          ))}
        </div>
      )}
      {canRespond && stance && (
        <ReasonForm stance={stance} saving={saving} error={error} onSave={save} onCancel={() => setStance(null)} />
      )}
    </div>
  );
}

/** One finding: the problem, its badges, where in the essay, and the answer controls. */
function FindingRow({ finding: f, canRespond, onAnswered, showAssignment }) {
  const roots = f.root_causes || [];
  const stance = f.teacher_response?.stance;
  return (
    <div className={`finding-row${stance ? ` answered stance-${stance}` : ""}`}>
      <div className="finding-top">
        <strong className="finding-condition">{f.condition ? sentenceCase(f.condition) : "Growth area"}</strong>
        <span className="finding-badges">
          <SupportChip supportLevel={f.support_level} label={f.support_level_label} />
          <ConfidenceBadge label={f.confidence_label} />
        </span>
      </div>
      <p className="small muted">
        {locationText(f.summary)}
        {showAssignment && f.assignment_title ? ` · ${f.assignment_title}, ${formatDate(f.submitted_at)}` : ""}
      </p>
      {f.evidence?.length > 0 && (
        <table className="evidence-table">
          <thead>
            <tr>
              <th scope="col">Where in the essay</th>
              <th scope="col">What the AI saw</th>
            </tr>
          </thead>
          <tbody>
            {f.evidence.map((e, i) => (
              <tr key={i}>
                <td className="nowrap">
                  <span className="para-tag">Paragraph {e.paragraph}</span>
                </td>
                <td>{e.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {roots.length > 0 && (
        <div className="root-cause">
          <span className="small strong">Where it may come from</span>
          {roots.map((r, i) => (
            <p key={i} className="root-cause-row">
              An earlier skill: <SkillName code={r.standard_code} name={r.concept} />
              {r.condition && <> ({r.condition})</>}
              {r.rationale && <span className="muted">: {r.rationale}</span>}
            </p>
          ))}
        </div>
      )}
      {(f.pattern || f.skill_state) && (
        <p className="tag-row">
          {f.pattern && <span className="tag">{PATTERN[f.pattern] || f.pattern}</span>}
          {f.skill_state && <span className="tag">{SKILL_STATE[f.skill_state] || f.skill_state}</span>}
        </p>
      )}
      <AnswerControls finding={f} canRespond={canRespond} onAnswered={onAnswered} />
    </div>
  );
}

/** Agree / disagree / dismiss every finding in a skill at once (one answer row per finding). */
function GroupAnswer({ group, onAnswered }) {
  const [stance, setStance] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(null);
  const n = group.findings.length;

  const save = async (reason) => {
    setSaving(true);
    setError(null);
    const results = await Promise.allSettled(
      group.findings.map((f) => api.respondToFinding(f.id, bodyFor(stance, reason)).then((saved) => [f.id, saved]))
    );
    const ok = results.filter((r) => r.status === "fulfilled").map((r) => r.value);
    ok.forEach(([id, saved]) => onAnswered?.(id, saved));
    setSaving(false);
    if (ok.length < n) {
      setError(`Saved ${ok.length} of ${n}. ${results.find((r) => r.status === "rejected").reason?.message || ""}`);
    } else {
      setDone(`Saved your answer on all ${n}.`);
      setStance(null);
    }
  };

  const label = { agree: `Agree with all ${n}`, disagree: `Disagree with all ${n}`, dismiss: `Dismiss all ${n}` };
  return (
    <div className="group-answer">
      {!stance && (
        <div className="row">
          {STANCES.map(([value]) => (
            <button key={value} type="button" className="btn btn-sm" onClick={() => (setDone(null), setStance(value))}>
              {label[value]}
            </button>
          ))}
          {done && <span className="small muted">{done}</span>}
        </div>
      )}
      {stance && (
        <fieldset className="answer-all" aria-label={`Answer every finding for ${group.name}`}>
          <legend className="small strong">
            {label[stance]} findings for {group.name}, at every grade level
          </legend>
          <ReasonForm
            stance={stance}
            saving={saving}
            error={error}
            onSave={save}
            onCancel={() => setStance(null)}
            saveLabel={`Save for all ${n}`}
          />
        </fieldset>
      )}
    </div>
  );
}

/** A skill across grade levels: a one-line summary that opens into each grade's standards and findings. */
function FindingGroup({ group, open, canRespond, onAnswered, showAssignment }) {
  const answered = group.findings.filter((f) => f.teacher_response).length;
  return (
    <details className="card finding-group" open={open}>
      <summary>
        <span className="finding-group-title">
          <span className="finding-group-caret" aria-hidden="true">▸</span>
          <span className="skill-name">
            <span className="skill-title">{group.name}</span>
            {group.grades.length > 0 && <span className="skill-grade">Gr {group.grades.join(", ")}</span>}
            {group.strand && <span className="skill-strand">{group.strand}</span>}
          </span>
          {group.worst && <SupportChip supportLevel={group.worst} />}
          <ConfidenceBadge label={group.topConfidenceLabel} />
        </span>
        <span className="finding-group-count">
          {group.findings.length} flagged
          {showAssignment && group.assignments > 1 ? ` in ${group.assignments} assignments` : ""}
          {answered > 0 ? ` · ${answered} answered` : ""}
        </span>
        {group.problems.length > 0 && (
          <span className="finding-group-problems">
            {group.problems.slice(0, 5).map((p) => (
              <span key={p.text} className="problem-chip">
                {sentenceCase(p.text)}
                {p.count > 1 && <strong> ×{p.count}</strong>}
              </span>
            ))}
          </span>
        )}
      </summary>
      <div className="finding-group-body">
        {canRespond && <GroupAnswer group={group} onAnswered={onAnswered} />}
        {group.byGrade.map((g) => (
          <section key={g.grade} className="grade-block" aria-label={`Grade ${g.grade} level`}>
            <h4 className="grade-block-title">{g.grade ? `Grade ${g.grade} level` : "Other"}</h4>
            {g.standards.map((s) => (
              <div key={s.code} className="standard-block">
                <p className="standard">
                  <strong>Missouri standard {s.code}:</strong> {fullStandard(s.description, s.detail)}
                </p>
                {s.findings.map((f) => (
                  <FindingRow
                    key={f.id}
                    finding={f}
                    canRespond={canRespond}
                    onAnswered={onAnswered}
                    showAssignment={showAssignment}
                  />
                ))}
              </div>
            ))}
          </section>
        ))}
      </div>
    </details>
  );
}

/**
 * The student's findings for one assignment (or all), one collapsible group per skill. The class's
 * teacher can agree, disagree or dismiss each finding, or every finding for a skill at once.
 */
export default function FindingsTab({ findings, canRespond = false, onAnswered }) {
  const assignments = useMemo(() => {
    const seen = new Map();
    for (const f of findings || []) {
      if (!seen.has(f.assignment_id)) {
        seen.set(f.assignment_id, { id: f.assignment_id, title: f.assignment_title, submitted_at: f.submitted_at, n: 0 });
      }
      seen.get(f.assignment_id).n += 1;
    }
    return [...seen.values()]; // newest first (backend order)
  }, [findings]);

  // The assignment lives in the URL (?assignment=) so the class list can link straight to it.
  // Unknown or missing: the student's latest assignment.
  const [params, setParams] = useSearchParams();
  const wanted = params.get("assignment");
  const assignment =
    wanted === "all" || assignments.some((a) => a.id === wanted) ? wanted : assignments[0]?.id || "";
  const setAssignment = (id) => setParams({ assignment: id }, { replace: true });
  const current = assignments.find((a) => a.id === assignment);
  const [confidence, setConfidence] = useState("");
  const [sortBy, setSortBy] = useState("confidence");
  const openSkill = params.get("skill"); // from the skill grid or a skill page: open this skill only

  if (!findings?.length) {
    return <EmptyState title="Nothing flagged">The AI didn't flag anything in this student's reviewed work.</EmptyState>;
  }

  const inAssignment = findings.filter((f) => !assignment || assignment === "all" || f.assignment_id === assignment);
  const shown = inAssignment.filter((f) => !confidence || f.confidence_label === confidence);
  const groups = sortGroups(groupFindings(shown), sortBy);
  const top = groupFindings(shown.map((f) => ({ ...f, concept: "all" })))[0]?.problems[0]; // across every skill

  return (
    <div className="stack">
      <div className="toolbar card">
        <label className="field-inline">
          Assignment
          <select aria-label="Assignment" value={assignment} onChange={(e) => setAssignment(e.target.value)}>
            <option value="all">All assignments ({findings.length})</option>
            {assignments.map((a) => (
              <option key={a.id} value={a.id}>
                {a.title} ({a.n})
              </option>
            ))}
          </select>
        </label>
        <label className="field-inline">
          How sure the AI is
          <select value={confidence} onChange={(e) => setConfidence(e.target.value)}>
            <option value="">Any</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
        </label>
        <label className="field-inline">
          Sort
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
            <option value="confidence">Most sure first</option>
            <option value="support">Most support needed first</option>
          </select>
        </label>
        <span className="small muted">
          Showing {shown.length} of {inAssignment.length}
        </span>
      </div>
      {current && (
        <h2 className="section-title">
          {current.title} <span className="muted small">· submitted {formatDate(current.submitted_at)}</span>
        </h2>
      )}
      <PageGuide>
        What the AI noticed this student could improve, one row per skill. Open a skill to see each grade level's
        standard, the problems the AI saw and where in the essay.
        {canRespond
          ? " Agree, disagree or dismiss each one, or every finding for a skill at once."
          : " These are AI suggestions, not grades."}
      </PageGuide>
      {shown.length === 0 && <p className="notice">No findings match these filters.</p>}
      {groups.length > 0 && (
        <p className="summary-sentence">
          {groups.length} {groups.length === 1 ? "skill" : "skills"} flagged ({shown.length}{" "}
          {shown.length === 1 ? "finding" : "findings"}).
          {top && (
            <>
              {" "}Most common problem: <strong>{sentenceCase(top.text)}</strong>
              {top.count > 1 ? ` (${top.count} times)` : ""}.
            </>
          )}
        </p>
      )}
      {groups.map((g) => (
        <FindingGroup
          key={g.name}
          group={g}
          open={openSkill ? g.name === openSkill : groups.length === 1}
          canRespond={canRespond}
          onAnswered={onAnswered}
          showAssignment={assignment === "all"}
        />
      ))}
    </div>
  );
}
