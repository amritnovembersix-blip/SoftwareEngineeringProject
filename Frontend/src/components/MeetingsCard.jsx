import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import MeetingsList from "./MeetingsList.jsx";
import ScheduleMeeting from "./ScheduleMeeting.jsx";
import { Status } from "./ui.jsx";

/** A student's meetings on their page. A teacher can schedule and cancel; others read. */
export default function MeetingsCard({ studentId, classroomId, concepts, canSchedule = false }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [formOpen, setFormOpen] = useState(false);

  const load = useCallback(
    () =>
      api
        .studentMeetings(studentId)
        .then((d) => setData(d?.meetings || []))
        .catch(setError),
    [studentId]
  );

  useEffect(() => {
    setData(null);
    load();
  }, [load]);

  return (
    <section className="card stack" aria-labelledby="meetings-title">
      <div className="row-between wrap">
        <h2 id="meetings-title" className="section-title">
          Meetings
        </h2>
        {canSchedule && (
          <button type="button" className="btn btn-sm" onClick={() => setFormOpen((o) => !o)} aria-expanded={formOpen}>
            Schedule meeting
          </button>
        )}
      </div>
      {canSchedule && formOpen && (
        <ScheduleMeeting
          classroomId={classroomId}
          studentId={studentId}
          concepts={concepts}
          onScheduled={() => {
            setFormOpen(false);
            load();
          }}
        />
      )}
      <Status loading={!data && !error} error={error}>
        {data && data.length === 0 && <p className="small muted">No meetings scheduled.</p>}
        {data && data.length > 0 && (
          <MeetingsList key={data.map((m) => m.meeting_id + m.status).join()} meetings={data} canCancel={canSchedule} />
        )}
      </Status>
    </section>
  );
}
