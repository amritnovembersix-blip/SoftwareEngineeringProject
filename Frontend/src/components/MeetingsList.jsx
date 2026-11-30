import { useState } from "react";
import { api, formatDate } from "../api.js";
import { StudentLink } from "./ui.jsx";

const PILL = { scheduled: "pill-in_progress", cancelled: "pill-not_reviewed" };

/** A table of meetings. Cancel is offered on scheduled ones when `canCancel`. */
export default function MeetingsList({ meetings, classroomId, showStudent = false, canCancel = false }) {
  const [rows, setRows] = useState(meetings);
  const [message, setMessage] = useState(null);

  async function cancel(id) {
    setMessage(null);
    try {
      const updated = await api.cancelMeeting(id);
      setRows((rs) => rs.map((m) => (m.meeting_id === id ? updated : m)));
    } catch (e) {
      setMessage(e.message || String(e));
    }
  }

  return (
    <>
      {message && (
        <p className="notice error" role="alert">
          {message}
        </p>
      )}
      <div className="table-box">
        <table>
          <thead>
            <tr>
              <th>When</th>
              {showStudent && <th>Student</th>}
              <th>Skill</th>
              <th>Note</th>
              <th>Status</th>
              {canCancel && <th />}
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.meeting_id}>
                <td className="nowrap">{formatDate(m.starts_at, { withTime: true })}</td>
                {showStudent && (
                  <td>
                    <StudentLink classroomId={classroomId} studentId={m.student_id} bare />
                  </td>
                )}
                <td>{m.concept_name ? `${m.concept_name} (${m.concept_code})` : "—"}</td>
                <td className="small">{m.note || "—"}</td>
                <td>
                  <span className={`pill ${PILL[m.status] || ""}`}>{m.status_label}</span>
                </td>
                {canCancel && (
                  <td className="right">
                    {m.status === "scheduled" && (
                      <button type="button" className="btn btn-sm" onClick={() => cancel(m.meeting_id)}>
                        Cancel
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
