/** The two classes Compare opens with: two sections of the same course (same grade and subject)
 * when there are any, else the first two. Classes with review data come first, so an empty class
 * isn't picked over one with results. Ids are "" when there aren't enough classes. */
export function defaultPair(classes) {
  const all = classes || [];
  const list = [...all.filter((c) => c.review_source), ...all.filter((c) => !c.review_source)];
  const course = (c) => `${c.subject || ""}|${c.grade_level}`;
  for (let i = 0; i < list.length; i += 1) {
    const twin = list.find((c, j) => j > i && course(c) === course(list[i]));
    if (twin) return [list[i].id, twin.id];
  }
  return [list[0]?.id || "", list[1]?.id || ""];
}

/** Teachers can compare only their own classes (the backend returns 403 otherwise). */
export function compareSubtitle(isPrincipal) {
  return isPrincipal
    ? "Put any two classes in the school side by side, for example two sections of the same course."
    : "Put two of your classes side by side, for example two sections of the same course.";
}
