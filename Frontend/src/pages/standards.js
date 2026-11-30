/** The concept a standard belongs to: "9-10.W.3.A.a" -> "9-10.W.3.A" (grade.strand.bigIdea.concept). */
export const conceptOf = (standardCode) => String(standardCode || "").split(".").slice(0, 4).join(".");

/**
 * { conceptCode: MLS description } from the findings and strengths already loaded for a student.
 * The concepts endpoint doesn't return the standard's text, so skills the AI never flagged or
 * praised have none until the backend adds it.
 */
export function conceptDescriptions(findings, strengths) {
  const out = {};
  for (const row of [...(findings || []), ...(strengths || [])]) {
    const concept = conceptOf(row.standard_code);
    if (row.standard_description && concept && !out[concept]) out[concept] = row.standard_description.trim();
  }
  return out;
}
