import { gradeOf } from "../components/ui.jsx";

const SUPPORT_RANK = { approaching: 1, developing: 2, beginning: 3 };
const SUPPORT_KEY = ["", "approaching", "developing", "beginning"];
const num = (x) => parseInt(x, 10) || 0;

/**
 * Findings grouped by skill name (one group across grade levels), most serious first:
 * [{ name, strand, grades, findings, worst, rank, problems: [{text, count}], topConfidence,
 *    topConfidenceLabel, assignments, byGrade: [{ grade, standards: [{ code, description, detail, findings }] }] }].
 * `byGrade` puts the highest grade (the course's own) first; `problems` counts each finding's condition.
 */
export function groupFindings(findings) {
  const groups = new Map();
  for (const f of findings || []) {
    const name = f.concept || f.standard_code;
    if (!groups.has(name)) {
      groups.set(name, {
        name, strand: f.strand, grades: [], findings: [], rank: 0, counts: new Map(),
        topConfidence: null, topConfidenceLabel: null, assignmentIds: new Set(), grades2: new Map(),
      });
    }
    const g = groups.get(name);
    g.findings.push(f);
    const grade = gradeOf(f.standard_code) || "";
    if (grade && !g.grades.includes(grade)) g.grades.push(grade);
    g.rank = Math.max(g.rank, SUPPORT_RANK[f.support_level] || 0);
    if (f.condition) g.counts.set(f.condition, (g.counts.get(f.condition) || 0) + 1);
    if (f.confidence != null && (g.topConfidence == null || f.confidence > g.topConfidence)) {
      g.topConfidence = f.confidence;
      g.topConfidenceLabel = f.confidence_label;
    }
    if (f.assignment_id) g.assignmentIds.add(f.assignment_id);
    if (!g.grades2.has(grade)) g.grades2.set(grade, new Map());
    const standards = g.grades2.get(grade);
    if (!standards.has(f.standard_code)) {
      standards.set(f.standard_code, {
        code: f.standard_code,
        description: f.standard_description || null,
        detail: f.standard_detail || null,
        findings: [],
      });
    }
    standards.get(f.standard_code).findings.push(f);
  }
  return [...groups.values()]
    .map(({ counts, rank, assignmentIds, grades2, ...g }) => ({
      ...g,
      grades: g.grades.sort((a, b) => num(a) - num(b)),
      worst: SUPPORT_KEY[rank] || null,
      rank,
      assignments: assignmentIds.size,
      problems: [...counts.entries()]
        .map(([text, count]) => ({ text, count }))
        .sort((a, b) => b.count - a.count || a.text.localeCompare(b.text)),
      byGrade: [...grades2.entries()]
        .sort(([a], [b]) => num(b) - num(a))
        .map(([grade, standards]) => ({
          grade,
          standards: [...standards.values()].sort((a, b) => a.code.localeCompare(b.code)),
        })),
    }))
    .sort((a, b) => b.rank - a.rank || b.findings.length - a.findings.length || a.name.localeCompare(b.name));
}

/** "confidence": the skill the AI is surest about first; "support": the most support needed first. */
export function sortGroups(groups, by = "confidence") {
  const byConfidence = (a, b) => (b.topConfidence ?? -1) - (a.topConfidence ?? -1);
  const bySupport = (a, b) => b.rank - a.rank;
  const tie = (a, b) => b.findings.length - a.findings.length || a.name.localeCompare(b.name);
  const [first, second] = by === "support" ? [bySupport, byConfidence] : [byConfidence, bySupport];
  return [...groups].sort((a, b) => first(a, b) || second(a, b) || tie(a, b));
}

/** "1, 2 and 4" */
const listWords = (items) => (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`);

/**
 * The AI's summary names the segments it saw the problem in ("Grammar: growth area in S1, S2.").
 * Say that in words: "Seen in paragraphs 1 and 2". Any other summary comes back unchanged.
 * (A one-paragraph essay is split into sentences instead; the review doesn't store which, so this
 * says "paragraph" like the evidence rows do.)
 */
export function locationText(summary) {
  const m = /growth area in ((?:S\d+(?:,\s*)?)+)\.?\s*$/.exec(summary || "");
  if (!m) return summary;
  const nums = m[1].split(",").map((s) => s.trim().replace(/^S/, "")).filter(Boolean);
  return `Seen in ${nums.length === 1 ? "paragraph" : "paragraphs"} ${listWords(nums)}`;
}
