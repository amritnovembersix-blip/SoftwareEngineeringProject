import { api } from "../api.js";

/**
 * Assignments, built from each student's findings (there's no assignments endpoint yet).
 *
 * "Same assignment" across a teacher's classes: in the demo data an assignment id is
 * `<assignment>@<class>`, so the part before "@" names the assignment. A real LMS makes a separate
 * assignment per section, so production needs a rule of its own (same title, or a teacher-set link).
 * Findings carry no classroom id, so a student enrolled in two of the teacher's classes would
 * show both classes' work (needs a classroom filter on findings; team issue #41).
 */
export const assignmentKey = (id) => String(id || "").split("@")[0];

/** { studentId: findings[] } for every student whose call worked (one GET per student). */
export async function loadFindingsByStudent(studentIds) {
  const results = await Promise.allSettled(studentIds.map((id) => api.findings(id)));
  const out = {};
  results.forEach((r, i) => {
    if (r.status === "fulfilled") out[studentIds[i]] = r.value || [];
  });
  return out;
}

const byCountDesc = (a, b) => b.count - a.count;

/**
 * One class's findings grouped by assignment, newest first:
 * [{ id, key, title, date, total, students: [{student_id, count}], skills: [{code, name, count}] }].
 * Students with nothing flagged on an assignment aren't listed under it.
 */
export function groupFindingsByAssignment(findingsByStudent) {
  const groups = new Map();
  for (const [studentId, findings] of Object.entries(findingsByStudent || {})) {
    for (const f of findings || []) {
      if (!groups.has(f.assignment_id)) {
        groups.set(f.assignment_id, {
          id: f.assignment_id,
          key: assignmentKey(f.assignment_id),
          title: f.assignment_title,
          date: f.submitted_at,
          total: 0,
          students: new Map(),
          skills: new Map(),
        });
      }
      const g = groups.get(f.assignment_id);
      g.total += 1;
      if (f.submitted_at && (!g.date || f.submitted_at < g.date)) g.date = f.submitted_at; // first submission
      g.students.set(studentId, (g.students.get(studentId) || 0) + 1);
      const skill = g.skills.get(f.standard_code) || { code: f.standard_code, name: f.concept, count: 0 };
      skill.count += 1;
      g.skills.set(f.standard_code, skill);
    }
  }
  return [...groups.values()]
    .map((g) => ({
      ...g,
      students: [...g.students].map(([student_id, count]) => ({ student_id, count })).sort(byCountDesc),
      skills: [...g.skills.values()].sort(byCountDesc),
    }))
    .sort((a, b) => String(b.date).localeCompare(String(a.date)));
}

/**
 * The teacher's assignments across classes, one entry per assignmentKey, newest first:
 * [{ key, title, date, classes: [{classroomId, name, assignmentId, total, studentCount}] }].
 * `perClass` is [{ classroom: {id, name}, groups: groupFindingsByAssignment(...) }].
 */
export function mergeAcrossClasses(perClass) {
  const merged = new Map();
  for (const { classroom, groups } of perClass || []) {
    for (const g of groups || []) {
      if (!merged.has(g.key)) merged.set(g.key, { key: g.key, title: g.title, date: g.date, classes: [] });
      const m = merged.get(g.key);
      if (String(g.date) > String(m.date)) m.date = g.date;
      m.classes.push({
        classroomId: classroom.id,
        name: classroom.name,
        assignmentId: g.id,
        total: g.total,
        studentCount: g.students.length,
      });
    }
  }
  return [...merged.values()].sort((a, b) => String(b.date).localeCompare(String(a.date)));
}
