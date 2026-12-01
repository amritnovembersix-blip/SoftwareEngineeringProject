import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";

/**
 * A class's peer tutoring pairs (GET /classrooms/{id}/peer-pairs) and the teacher's one-time
 * approve / reject (PATCH /peer-pairs/{id}). On an error (409: already decided) it keeps the
 * backend's message and reloads, so the page shows the real state.
 */
export default function usePeerPairs(classroomId) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);
  const [message, setMessage] = useState(null);

  const load = useCallback(
    () =>
      api
        .peerPairs(classroomId)
        .then((d) => {
          setData(d);
          setError(null);
        })
        .catch(setError),
    [classroomId]
  );

  useEffect(() => {
    setData(null);
    load();
  }, [load]);

  /** Decide a suggested pair, or (with `from`, the status shown) end an approved one or undo a decision. */
  const decide = async (pairId, status, from) => {
    setBusy(pairId);
    setMessage(null);
    try {
      const updated = await (from ? api.decidePair(pairId, status, from) : api.decidePair(pairId, status));
      setData((d) => {
        const pairs = d.pairs.map((p) => (p.pair_id === pairId ? updated : p));
        return { ...d, pairs, pending: pairs.filter((p) => p.status === "suggested").length };
      });
    } catch (e) {
      setMessage(e.message || String(e));
      await load();
    } finally {
      setBusy(null);
    }
  };

  return { data, error, busy, message, decide, pairs: data?.pairs || [] };
}
