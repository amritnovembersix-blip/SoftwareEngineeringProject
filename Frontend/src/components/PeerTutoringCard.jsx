import { formatDate, shortId } from "../api.js";
import usePeerPairs from "./usePeerPairs.js";
import { StudentLink } from "./ui.jsx";

const skill = (p) => p.concept_name || p.skill_code;

/** One approved pair in the "Tutors" or "Gets help from" box. */
function PairRow({ p, classroomId, partnerId, canDecide, busy, decide }) {
  return (
    <li className="pair-row">
      <span className="pair-partner">
        <StudentLink classroomId={classroomId} studentId={partnerId} bare />
      </span>
      <span className="pair-skill">
        <strong>{skill(p)}</strong>
        {p.decided_at && <span className="small muted">since {formatDate(p.decided_at)}</span>}
      </span>
      {canDecide && (
        <button
          type="button"
          className="btn btn-sm"
          disabled={busy === p.pair_id}
          onClick={() => decide(p.pair_id, "rejected", "approved")}
          aria-label={`End pairing with ${shortId(partnerId)} on ${skill(p)}`}
        >
          End pairing
        </button>
      )}
    </li>
  );
}

/**
 * FR7 on a student's page: who they tutor and who tutors them (approved pairs, which the teacher can
 * end), the analysis's suggestions involving them to approve or reject, and the ones turned down or
 * ended, which can go back to the suggestions.
 */
export default function PeerTutoringCard({ classroomId, studentId, canDecide = false }) {
  const { data, error, busy, message, decide, pairs } = usePeerPairs(classroomId);
  const mine = pairs.filter((p) => p.tutor.student_id === studentId || p.tutee.student_id === studentId);
  const approved = mine.filter((p) => p.status === "approved");
  const tutoring = approved.filter((p) => p.tutor.student_id === studentId);
  const helpedBy = approved.filter((p) => p.tutee.student_id === studentId);
  const suggested = mine.filter((p) => p.status === "suggested");
  const declined = mine.filter((p) => p.status === "rejected");

  const other = (p) => (p.tutor.student_id === studentId ? p.tutee : p.tutor);
  const partner = (p) => <StudentLink classroomId={classroomId} studentId={other(p).student_id} bare />;
  const rowProps = { classroomId, canDecide, busy, decide };

  return (
    <section className="card stack" id="peer-tutoring" aria-labelledby="peer-card-title">
      <div>
        <h2 id="peer-card-title" className="section-title">Peer tutoring</h2>
        <p className="small muted">
          SASS suggests pairing a student who met a skill on each of their last 3 pieces of work with one who needs attention on it. Nothing happens
          until the teacher approves, and an approved pair can be ended at any time.
        </p>
      </div>
      {message && (
        <p className="notice error" role="alert">
          {message}
        </p>
      )}
      {error && <p className="small muted">Couldn't load peer tutoring: {error.message || String(error)}</p>}
      {data && mine.length === 0 && <p className="notice">No peer tutoring for this student yet.</p>}

      {(tutoring.length > 0 || helpedBy.length > 0) && (
        <div className="pair-boxes">
          <div className="pair-box">
            <h3 className="pair-box-title">Tutors</h3>
            {tutoring.length === 0 ? (
              <p className="small muted">Not tutoring anyone.</p>
            ) : (
              <ul className="plain-list" aria-label="Tutoring">
                {tutoring.map((p) => (
                  <PairRow key={p.pair_id} p={p} partnerId={other(p).student_id} {...rowProps} />
                ))}
              </ul>
            )}
          </div>
          <div className="pair-box">
            <h3 className="pair-box-title">Gets help from</h3>
            {helpedBy.length === 0 ? (
              <p className="small muted">No tutor yet.</p>
            ) : (
              <ul className="plain-list" aria-label="Gets help from">
                {helpedBy.map((p) => (
                  <PairRow key={p.pair_id} p={p} partnerId={other(p).student_id} {...rowProps} />
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {suggested.length > 0 && (
        <div>
          <h3 className="pair-box-title" id="pair-suggested-title">
            Suggested by the analysis ({suggested.length})
          </h3>
          <div className="table-box">
            <table aria-label="Suggested pairs">
              <thead>
                <tr>
                  <th>Skill</th>
                  <th>Pairing</th>
                  <th>Their status on it</th>
                  {canDecide && <th />}
                </tr>
              </thead>
              <tbody>
                {suggested.map((p) => (
                  <tr key={p.pair_id}>
                    <td>
                      <strong>{skill(p)}</strong>
                    </td>
                    <td>
                      {p.tutor.student_id === studentId ? "Could tutor " : "Could get help from "}
                      {partner(p)}
                    </td>
                    <td className="small muted">{other(p).status_label || "—"}</td>
                    {canDecide && (
                      <td className="right nowrap">
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          disabled={busy === p.pair_id}
                          onClick={() => decide(p.pair_id, "approved")}
                        >
                          Approve
                        </button>{" "}
                        <button
                          type="button"
                          className="btn btn-sm"
                          disabled={busy === p.pair_id}
                          onClick={() => decide(p.pair_id, "rejected")}
                        >
                          Reject
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {declined.length > 0 && (
        <details className="pair-declined">
          <summary className="small">
            {declined.length} turned down or ended
          </summary>
          <ul className="plain-list">
            {declined.map((p) => (
              <li key={p.pair_id} className="pair-row">
                <span className="pair-partner">{partner(p)}</span>
                <span className="pair-skill">
                  {p.tutor.student_id === studentId ? "Tutor on " : "Getting help on "}
                  <strong>{skill(p)}</strong>
                  {p.decided_at && <span className="small muted">{formatDate(p.decided_at)}</span>}
                </span>
                {canDecide && (
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={busy === p.pair_id}
                    onClick={() => decide(p.pair_id, "suggested", "rejected")}
                  >
                    Undo
                  </button>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
