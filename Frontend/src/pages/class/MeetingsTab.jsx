import { useEffect, useState } from "react";
import { api, getUser } from "../../api.js";
import MeetingsList from "../../components/MeetingsList.jsx";
import { EmptyState, PageGuide, Status } from "../../components/ui.jsx";

/** Every meeting in this class, upcoming first (FR6). Schedule them from a student's page. */
export default function MeetingsTab({ ctx }) {
  const { classroomId } = ctx;
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    setData(null);
    api
      .meetings(classroomId)
      .then((d) => active && setData(d?.meetings || []))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [classroomId]);

  return (
    <section className="stack" aria-label="Meetings">
      <PageGuide>Meetings with students in this class. To schedule one, open the student and click Schedule meeting.</PageGuide>
      <Status loading={!data && !error} error={error}>
        {data && data.length === 0 && <EmptyState title="No meetings yet">Schedule one from a student's page.</EmptyState>}
        {data && data.length > 0 && (
          <MeetingsList meetings={data} classroomId={classroomId} showStudent canCancel={getUser()?.role !== "admin"} />
        )}
      </Status>
    </section>
  );
}
