const SUBJECT_NAME = { ela: "English" };

/**
 * Classes grouped by course (subject + grade), lowest grade first, sections in their given order.
 * There's no honors/track field in the API yet, so "English 9 Honors" would group with "English 9".
 */
export function groupByCourse(classes) {
  const groups = new Map();
  for (const c of classes || []) {
    const key = `${c.subject || ""}-${c.grade_level}`;
    if (!groups.has(key)) {
      const subject = SUBJECT_NAME[c.subject] || (c.subject || "").toUpperCase() || "Grade";
      groups.set(key, { key, label: `${subject} ${c.grade_level}`, grade: Number(c.grade_level) || 0, classes: [] });
    }
    groups.get(key).classes.push(c);
  }
  return [...groups.values()].sort((a, b) => a.grade - b.grade || a.label.localeCompare(b.label));
}
