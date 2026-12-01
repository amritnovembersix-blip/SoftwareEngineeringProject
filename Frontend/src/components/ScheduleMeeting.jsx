import { useState } from "react";
import { api } from "../api.js";

/** The teacher's form for a meeting with one student (FR6). */
export default function ScheduleMeeting({ classroomId, studentId, concepts, onScheduled }) {
  const list = concepts || [];
  const firstNeed = list.find((c) => c.status === "needs_attention");
  const [when, setWhen] = useState("");
  const [concept, setConcept] = useState(firstNeed?.concept_code || "");
  const [note, setNote] = useState("");
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    if (!when) {
      setMessage("Pick a date and time.");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const m = await api.scheduleMeeting({
        classroom_id: classroomId,
        student_id: studentId,
        starts_at: new Date(when).toISOString(), // the browser's local time, sent as UTC
        concept_code: concept || null,
        note: note.trim(),
      });
      onScheduled?.(m);
    } catch (err) {
      setMessage(err.message || String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack meeting-form" onSubmit={submit}>
      <label className="field-inline">
        When
        <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
      </label>
      <label className="field-inline">
        Skill
        <select value={concept} onChange={(e) => setConcept(e.target.value)}>
          <option value="">No particular skill</option>
          {list.map((c) => (
            <option key={c.concept_code} value={c.concept_code}>
              {c.concept_name} ({c.concept_code}){c.status === "needs_attention" ? " · needs attention" : ""}
            </option>
          ))}
        </select>
      </label>
      <label className="field-inline">
        Note
        <input type="text" maxLength={200} value={note} onChange={(e) => setNote(e.target.value)}
               placeholder="What to go over (no student work)" />
      </label>
      {message && (
        <p className="notice error" role="alert">
          {message}
        </p>
      )}
      <div>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          Schedule
        </button>
      </div>
    </form>
  );
}
