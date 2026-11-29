import { useState } from "react";
import { ConfidenceBadge, SkillName, SupportChip } from "./ui.jsx";

// Plain words for the AI's pattern and skill-state tags.
const PATTERN = { consistent: "Happens throughout the essay", occasional: "Happens now and then" };
const SKILL_STATE = { missing: "Skill not used", misapplied: "Skill used, but not correctly" };

/**
 * One growth area the AI found, read-only: the standard, how much support the student needs,
 * how sure the AI is (a word, never a percentage), and the paragraph-level evidence.
 * Answering findings (agree / disagree / dismiss) is left out of this release.
 */
/** "unclear opening" -> "Unclear opening" */
export const sentenceCase = (text) => (text ? text.charAt(0).toUpperCase() + text.slice(1) : text);

/** The whole standard: its stem plus the specific sub-expectation, e.g. "...apply standard English
 * grammar to: use subject/verb agreement in sentences". */
export const fullStandard = (description, detail) =>
  [description, detail].filter(Boolean).map((t) => t.trim()).join(" ");

/** The specific skill on one line, e.g. "Use subject/verb agreement in sentences". */
export function StandardDetail({ detail }) {
  if (!detail) return null;
  return <p className="standard-detail">{sentenceCase(detail.trim())}</p>;
}

export default function FindingCard({ finding: f, showSkill = true }) {
  const [showStandard, setShowStandard] = useState(false);
  const roots = f.root_causes || [];

  return (
    <article className="card finding2">
      {f.condition && <h4 className="finding-condition">{sentenceCase(f.condition)}</h4>}
      <div className="finding-top">
        {showSkill ? <SkillName code={f.standard_code} name={f.concept} strand={f.strand} /> : <span />}
        <span className="finding-badges">
          <SupportChip supportLevel={f.support_level} label={f.support_level_label} />
          <ConfidenceBadge label={f.confidence_label} />
        </span>
      </div>

      <StandardDetail detail={f.standard_detail} />
      <p className="finding-summary">{f.summary}</p>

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

      {f.evidence?.length > 0 && (
        <div className="evidence">
          <span className="small strong muted">Where in the essay</span>
          {f.evidence.map((e, i) => (
            <div key={i} className="evidence-row">
              <span className="para-tag" title={`Paragraph ${e.paragraph}`}>Paragraph {e.paragraph}</span>
              <span>{e.reason}</span>
            </div>
          ))}
        </div>
      )}

      <button
        type="button"
        className="btn-link-inline small"
        aria-expanded={showStandard}
        onClick={() => setShowStandard((s) => !s)}
      >
        {showStandard ? "Hide what the standard says" : "What does this standard say?"}
      </button>
      {showStandard && (
        <p className="standard">
          <strong>Missouri standard {f.standard_code}:</strong> {fullStandard(f.standard_description, f.standard_detail)}
        </p>
      )}
    </article>
  );
}