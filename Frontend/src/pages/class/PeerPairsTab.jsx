import { useCallback, useEffect, useState } from "react";
import { api, formatDate } from "../../api.js";
import { EmptyState, PageGuide, SkillName, Status, StudentLink } from "../../components/ui.jsx";

const PILL = { suggested: "pill-in_progress", approved: "pill-succeeded", rejected: "pill-not_reviewed" };

/**
 * FR7: peer tutoring suggestions for one class. The analysis pairs a student who is secure on a
 * skill with one who needs attention on it; the teacher approves or rejects each pair once.
 */
export default function PeerPairsTab({ ctx }) {
  const { classroomId } = ctx;
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);
  const [message, setMessage] = useState(null);

  const load = useCallback(() => {
    return api
      .peerPairs(classroomId)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch(setError);
  }, [classroomId]);

  useEffect(() => {
    setData(null);
    load();
  }, [load]);

  async function decide(pairId, status) {
    setBusy(pairId);
    setMessage(null);
    try {
      const updated = await api.decidePair(pairId, status);
      setData((d) => ({
        ...d,
        pending: d.pairs.filter((p) => p.pair_id !== pairId && p.status === "suggested").length,
        pairs: d.pairs.map((p) => (p.pair_id === pairId ? updated : p)),
      }));
    } catch (e) {
      setMessage(e.message || String(e));
      await load();
    } finally {
      setBusy(null);
    }
  }

  const pairs = data?.pairs || [];

  return (
    <section aria-labelledby="pairs-title">
      <h2 id="pairs-title">Peer tutoring suggestions</h2>
      <PageGuide>
        SASS pairs a student who is secure on a skill with one who needs attention on it. Nothing happens until you
        approve.
      </PageGuide>

      {message && (
        <p className="notice error" role="alert">
          {message}
        </p>
      )}

      <Status loading={!data && !error} error={error}>
        {data && pairs.length === 0 && (
          <EmptyState title="No peer tutoring suggestions yet">
            Suggestions appear after SASS analyzes the class's reviewed work.
          </EmptyState>
        )}
        {pairs.length > 0 && (
          <>
            <p className="small muted">
              {data.pending === 0 ? "Every suggestion has been decided." : `${data.pending} waiting for your decision.`}
            </p>
            <div className="table-box">
              <table>
                <thead>
                  <tr>
                    <th>Skill</th>
                    <th>Tutor</th>
                    <th>Gets help</th>
                    <th>Decision</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {pairs.map((p) => (
                    <tr key={p.pair_id}>
                      <td>
                        <SkillName code={p.skill_code} name={p.concept_name} strand={p.strand} compact showCode />
                      </td>
                      <td>
                        <StudentLink classroomId={classroomId} studentId={p.tutor.student_id} bare />
                        {p.tutor.status_label && <span className="small muted"> · {p.tutor.status_label}</span>}
                      </td>
                      <td>
                        <StudentLink classroomId={classroomId} studentId={p.tutee.student_id} bare />
                        {p.tutee.status_label && <span className="small muted"> · {p.tutee.status_label}</span>}
                      </td>
                      <td>
                        <span className={`pill ${PILL[p.status] || ""}`}>{p.status_label}</span>
                        {p.decided_at && <span className="small muted"> {formatDate(p.decided_at)}</span>}
                      </td>
                      <td className="right">
                        {p.status === "suggested" && (
                          <>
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
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Status>
    </section>
  );
}
