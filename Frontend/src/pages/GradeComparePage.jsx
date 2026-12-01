import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { EmptyState, PageGuide, Status, classPath } from "../components/ui.jsx";

/** Every class in one grade side by side (GET /grade-levels/{grade}/classes). */
export default function GradeComparePage() {
  const { grade } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    setData(null);
    api
      .gradeClasses(grade, "ela")
      .then((d) => active && setData(d))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [grade]);

  const classes = data?.classes || [];
  return (
    <div className="page-wrap">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/">Home</Link> <span aria-hidden="true">/</span> <span>Grade {grade}</span>
      </nav>
      <header className="page-head">
        <h1>Grade {grade} English, every class</h1>
        <p className="muted">Counts of skill results per class, so classes of different sizes can be compared fairly.</p>
      </header>
      <Status loading={!data && !error} error={error}>
        {data && classes.length === 0 && <EmptyState title="No classes in this grade" />}
        {classes.length > 0 && (
          <>
            <PageGuide>
              Each student has a result on each skill. "Needs attention" and "Secure" count those results; "Getting
              better" and "Getting worse" count the ones that changed over the term.
            </PageGuide>
            <div className="table-box">
              <table>
                <thead>
                  <tr>
                    <th>Class</th>
                    <th className="num">Students</th>
                    <th className="num">Students needing help</th>
                    <th className="num">Needs attention</th>
                    <th className="num">Secure</th>
                    <th className="num">Getting better</th>
                    <th className="num">Getting worse</th>
                  </tr>
                </thead>
                <tbody>
                  {classes.map((c) => (
                    <tr key={c.classroom_id}>
                      <td>
                        <Link to={classPath(c.classroom_id)}>{c.name}</Link>
                      </td>
                      <td className="num">{c.student_count}</td>
                      <td className="num">{c.students_needing_attention}</td>
                      <td className="num">{c.skill_statuses.needs_attention}</td>
                      <td className="num">{c.skill_statuses.secure}</td>
                      <td className="num">{c.skill_trends.improving}</td>
                      <td className="num">{c.skill_trends.declining}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Status>
    </div>
  );
}
