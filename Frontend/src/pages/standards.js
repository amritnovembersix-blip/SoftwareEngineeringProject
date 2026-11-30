/** The concept a standard belongs to: "9-10.W.3.A.a" -> "9-10.W.3.A" (grade.strand.bigIdea.concept). */
export const conceptOf = (standardCode) => String(standardCode || "").split(".").slice(0, 4).join(".");
