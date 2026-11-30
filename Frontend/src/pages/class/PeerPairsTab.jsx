import { Link } from "react-router-dom";
import { formatDate, getUser, shortId } from "../../api.js";
import usePeerPairs from "../../components/usePeerPairs.js";
import { EmptyState, PageGuide, SkillName, Status, StudentLink, studentPath } from "../../components/ui.jsx";

/**
 * FR7 for one class: the pairs the teacher approved (who is tutoring whom now), and which students
 * have suggestions waiting. Suggestions are approved or rejected on each student's page.
 */
export default function PeerPairsTab({ ctx }) {
  const { classroomId } = ctx;
  const { data, error, busy, message, decide, pairs } = usePeerPairs(classroomId);
  const canDecide = getUser()?.role === "teacher";
  const approved = pairs.filter((p) => p.status === "approved");
  const suggested = pairs.filter((p) => p.status === "suggested");
  const rejected = pairs.filter((p) => p.status === "rejected").length;

  // waiting suggestions by the student who would get help: [{ id, skills: Set, tutors }]
  const waiting = [];
  const byTutee = new Map();
  for (const p of suggested) {
    const id = p.tutee.student_id;
    if (!byTutee.has(id)) {
      byTutee.set(id, { id, skills: new Set(), tutors: 0 });
      waiting.push(byTutee.get(id));
    }
    byTutee.get(id).skills.add(p.concept_name || p.skill_code);
    byTutee.get(id).tutors += 1;
  }

  return (
    <section aria-labelledby="pairs-title" className="stack">
      <h2 id="pairs-title">Peer tutoring</h2>
      <PageGuide>
        Who is tutoring whom in this class. SASS suggests pairing a student who met a skill on each of their last 3 pieces of work with one who needs
        attention on it; approve or reject suggestions on each student's page, and end a pair here or there.
      </PageGuide>

      {message && (
        <p className="notice error" role="alert">
          {message}
        </p>
      )}
      <Status loading={!data && !error} error={error}>
        {data && pairs.length === 0 && (
          <EmptyState title="No peer tutoring yet">
            Suggestions appear after SASS analyzes the class's reviewed work.
          </EmptyState>
        )}
        {pairs.length > 0 && (
          <>
            <section className="card" aria-labelledby="current-pairs-title">
              <h3 id="current-pairs-title" className="section-title">Current pairs</h3>
              {approved.length === 0 ? (
                <p className="small muted">No pairs approved yet.</p>
              ) : (
                <div className="table-box">
                  <table aria-labelledby="current-pairs-title">
                    <thead>
                      <tr>
                        <th>Skill</th>
                        <th>Tutor</th>
                        <th>Gets help</th>
                        <th>Approved</th>
                        {canDecide && <th />}
                      </tr>
                    </thead>
                    <tbody>
                      {approved.map((p) => (
                        <tr key={p.pair_id}>
                          <td>
                            <SkillName code={p.skill_code} name={p.concept_name} strand={p.strand} compact showCode />
                          </td>
                          <td>
                            <StudentLink classroomId={classroomId} studentId={p.tutor.student_id} bare />
                          </td>
                          <td>
                            <StudentLink classroomId={classroomId} studentId={p.tutee.student_id} bare />
                            {p.tutee.status_label && <span className="small muted"> · now {p.tutee.status_label}</span>}
                          </td>
                          <td className="small muted">{p.decided_at ? formatDate(p.decided_at) : "—"}</td>
                          {canDecide && (
                            <td className="right">
                              <button
                                type="button"
                                className="btn btn-sm"
                                disabled={busy === p.pair_id}
                                onClick={() => decide(p.pair_id, "rejected", "approved")}
                              >
                                End pairing
                              </button>
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {waiting.length > 0 && (
              <section className="card" aria-labelledby="waiting-title">
                <h3 id="waiting-title" className="section-title">
                  Waiting for your decision ({suggested.length})
                </h3>
                <p className="small muted">Students who could get help, by suggestion. Open one to approve or reject.</p>
                <ul className="plain-list">
                  {waiting.map((w) => (
                    <li key={w.id}>
                      <Link className="mono" to={`${studentPath(classroomId, w.id)}/peer-tutoring`}>
                        {shortId(w.id)}
                      </Link>{" "}
                      <span className="small">
                        · {[...w.skills].join(", ")} ({w.tutors} possible {w.tutors === 1 ? "tutor" : "tutors"})
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {rejected > 0 && (
              <p className="small muted">
                {rejected} rejected {rejected === 1 ? "suggestion" : "suggestions"} not shown.
              </p>
            )}
          </>
        )}
      </Status>
    </section>
  );
}
