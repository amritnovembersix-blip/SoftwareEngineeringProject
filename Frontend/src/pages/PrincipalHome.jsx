import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { PageGuide, StatCard, Status, classPath } from "../components/ui.jsx";

const SUBJECT = { ela: "English" };

/** The principal's home. Metrics first: the school, each grade, then each class. */
export default function PrincipalHome() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    api
      .principalOverview()
      .then((d) => active && setData(d))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, []);

  const t = data?.totals;
  return (
    <div className="page-wrap">
      <header className="page-head">
        <h1>School overview</h1>
        <p className="muted">How every class is doing, and where students need the most support.</p>
      </header>
      <Status loading={!data && !error} error={error}>
        {data && (
          <div className="stack">
            <section className="stat-row" aria-label="School totals">
              <StatCard label="Classes" value={t.classes} />
              <StatCard label="Students" value={t.students} />
              <StatCard label="Students needing attention" value={t.students_need_attention} tone="warn"
                        hint="needed support on 2 of their last 3 pieces of work on some skill" />
              <StatCard label="Peer pairs to decide" value={t.pending_pairs} hint="waiting for a teacher's approval" />
              <StatCard label="Meetings this week" value={t.meetings_this_week} />
            </section>

            <section className="card" aria-labelledby="by-grade-title">
              <h2 id="by-grade-title" className="section-title">By grade</h2>
              <div className="table-box">
                <table>
                  <thead>
                    <tr>
                      <th>Grade</th>
                      <th className="num">Classes</th>
                      <th className="num">Students</th>
                      <th className="num">Needing attention</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.by_grade.map((g) => (
                      <tr key={`${g.grade_level}-${g.subject}`}>
                        <td>
                          <Link to={`/grades/${g.grade_level}`}>
                            Grade {g.grade_level} {SUBJECT[g.subject] || g.subject}
                          </Link>
                        </td>
                        <td className="num">{g.classes}</td>
                        <td className="num">{g.students}</td>
                        <td className="num">{g.students_need_attention}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="card" aria-labelledby="by-class-title">
              <h2 id="by-class-title" className="section-title">By class</h2>
              <PageGuide>
                Skill results getting better or worse over the term. A class that was retaught a skill should show
                more getting better than its twin.
              </PageGuide>
              <div className="table-box">
                <table>
                  <thead>
                    <tr>
                      <th>Class</th>
                      <th className="num">Students</th>
                      <th className="num">Needing attention</th>
                      <th className="num">Getting better</th>
                      <th className="num">Getting worse</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.classes.map((c) => (
                      <tr key={c.classroom_id}>
                        <td>
                          <Link to={classPath(c.classroom_id)}>{c.name}</Link>
                        </td>
                        <td className="num">{c.students}</td>
                        <td className="num">{c.students_need_attention}</td>
                        <td className="num">{c.improving}</td>
                        <td className="num">{c.declining}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}
      </Status>
    </div>
  );
}
