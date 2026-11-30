import { api } from "../api.js";

/**
 * Assignment helpers: per-class findings grouped by assignment, and the cross-class assignment list.
 *
 * "Same assignment" across a teacher's classes: in the demo data an assignment id is
 * `<assignment>@<class>`, so the part before "@" names the assignment. A real LMS makes a separate
 * assignment per section, so production needs a rule of its own (same title, or a teacher-set link).
 * Pass the classroom id when loading findings, so a student in two of the teacher's classes doesn't
 * mix both classes' work.
 */
export const assignmentKey = (id) => String(id || "").split("@")[0];

/** { studentId: findings[] } for every student whose call worked (one GET per student). With
 * `classroomId`, only that class's work (the backend's classroom filter). */
export async function loadFindingsByStudent(studentIds, classroomId) {
  const results = await Promise.allSettled(
    studentIds.map((id) => (classroomId ? api.findings(id, undefined, { classroomId }) : api.findings(id)))
  );
  const out = {};
  results.forEach((r, i) => {
    if (r.status === "fulfilled") out[studentIds[i]] = r.value || [];
  });
  return out;
}

const byCountDesc = (a, b) => b.count - a.count;

/**
 * One class's findings grouped by assignment, newest first:
 * [{ id, key, title, date, total, students: [{student_id, count, skills}], skills: [{code, name, count}],
 *    skillGroups: [{name, grades, students}] }].
 * `count` is findings; a student's `skills` and a skill group's `students` count a skill once across
 * grade levels ("Revise and Edit" at grades 6 and 9-10 is one skill). Students with nothing flagged on
 * an assignment aren't listed under it.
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
          names: new Map(), // skill name -> { grades: Set, students: Set }
          studentNames: new Map(), // student -> Set of skill names
        });
      }
      const g = groups.get(f.assignment_id);
      g.total += 1;
      if (f.submitted_at && (!g.date || f.submitted_at < g.date)) g.date = f.submitted_at; // first submission
      g.students.set(studentId, (g.students.get(studentId) || 0) + 1);
      const skill = g.skills.get(f.standard_code) || { code: f.standard_code, name: f.concept, count: 0 };
      skill.count += 1;
      g.skills.set(f.standard_code, skill);
      const name = f.concept || f.standard_code;
      const byName = g.names.get(name) || { grades: new Set(), students: new Set() };
      const grade = String(f.standard_code || "").split(".")[0];
      if (/^\d/.test(grade)) byName.grades.add(grade.replace("-", "–"));
      byName.students.add(studentId);
      g.names.set(name, byName);
      if (!g.studentNames.has(studentId)) g.studentNames.set(studentId, new Set());
      g.studentNames.get(studentId).add(name);
    }
  }
  return [...groups.values()]
    .map(({ names, studentNames, ...g }) => ({
      ...g,
      students: [...g.students]
        .map(([student_id, count]) => ({ student_id, count, skills: studentNames.get(student_id).size }))
        .sort((a, b) => b.skills - a.skills || b.count - a.count),
      skills: [...g.skills.values()].sort(byCountDesc),
      skillGroups: [...names]
        .map(([name, v]) => ({
          name,
          grades: [...v.grades].sort((a, b) => parseInt(a, 10) - parseInt(b, 10)),
          students: v.students.size,
        }))
        .sort((a, b) => b.students - a.students || a.name.localeCompare(b.name)),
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

const NO_MODULE = "Other assignments";

/**
 * The teacher's assignments across classes from GET /classrooms/{id}/assignments, one
 * entry per assignmentKey, newest due date first:
 * [{ key, title, type, due, module, focus, classes: [{ classroomId, name, assignmentId, reviewed,
 *    submissions, students_flagged, top_skills }] }].
 * `perClass` is [{ classroom: {id, name}, rows: assignments[] }].
 */
export function mergeAssignmentRows(perClass) {
  const merged = new Map();
  for (const { classroom, rows } of perClass || []) {
    for (const r of rows || []) {
      const key = assignmentKey(r.assignment_id);
      if (!merged.has(key)) {
        merged.set(key, {
          key, title: r.title, type: r.submission_type, due: r.due_at, module: r.module || NO_MODULE,
          focus: r.focus || [], classes: [],
        });
      }
      const m = merged.get(key);
      if (String(r.due_at || "") > String(m.due || "")) m.due = r.due_at;
      m.classes.push({
        classroomId: classroom.id,
        name: classroom.name,
        assignmentId: r.assignment_id,
        reviewed: r.reviewed,
        submissions: r.submissions,
        students_flagged: r.students_flagged,
        top_skills: r.top_skills || [],
      });
    }
  }
  return [...merged.values()].sort((a, b) => String(b.due || "").localeCompare(String(a.due || "")));
}

/** Assignments (newest first) grouped by unit, the unit with the newest work first: [{ module, items }]. */
export function groupByModule(items) {
  const groups = new Map();
  for (const a of items || []) {
    if (!groups.has(a.module)) groups.set(a.module, { module: a.module, items: [] });
    groups.get(a.module).items.push(a);
  }
  return [...groups.values()];
}
