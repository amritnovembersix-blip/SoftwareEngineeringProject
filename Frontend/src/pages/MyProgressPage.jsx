import { useEffect, useState } from "react";
import { api } from "../api.js";
import { EmptyState, Status } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import StudentPage from "./StudentPage.jsx";

/** A student account's home. Their own record in the class they're enrolled in. */
export default function MyProgressPage() {
  const { user } = useAuth();
  const [classes, setClasses] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    api
      .classrooms()
      .then((rows) => active && setClasses(rows || []))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, []);

  if (classes && classes.length === 0) {
    return (
      <div className="page-wrap">
        <h1>My progress</h1>
        <EmptyState title="You're not in a class yet">Your progress appears here once your teacher adds you.</EmptyState>
      </div>
    );
  }
  return (
    <Status loading={!classes && !error} error={error}>
      {classes && (
        <StudentPage studentId={user?.student_id} classroomId={classes[0].id} studentMode basePath="/me" />
      )}
    </Status>
  );
}
