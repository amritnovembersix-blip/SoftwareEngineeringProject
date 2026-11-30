import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { EmptyState, PageGuide, Status } from "../components/ui.jsx";

const GRADES = ["3", "4", "5", "6", "7", "8", "9", "10", "11", "12"];
const STRANDS = [
  ["W", "Writing"], ["L", "Language"], ["RL", "Reading literature"], ["RI", "Reading informational text"],
  ["R", "Reading (grades 3-5)"], ["RF", "Reading foundations"], ["SL", "Speaking and listening"],
];

/** The Missouri ELA standards, searchable by grade, strand and text (GET /standards). */
export default function StandardsPage() {
  const [params, setParams] = useSearchParams();
  const grade = params.get("grade") || "";
  const strand = params.get("strand") || "";
  const reviewed = params.get("reviewable") || "";
  const [q, setQ] = useState(params.get("q") || "");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  // Build on the URL as it is when the update runs, not as it was when it was scheduled: the search
  // below fires 250 ms after typing, and a filter changed in between must survive it. (React Router 6's
  // function form of setSearchParams also hands over the params of an earlier render, so use a ref.)
  const latest = useRef(params);
  latest.current = params;
  const set = (key, value) => {
    const next = new URLSearchParams(latest.current);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  // search as you type, after a short pause
  useEffect(() => {
    const id = setTimeout(() => {
      if ((latest.current.get("q") || "") !== q) set("q", q);
    }, 250);
    return () => clearTimeout(id);
  }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  const query = params.get("q") || "";
  useEffect(() => {
    let active = true;
    api
      .standards({ grade, strand, q: query, reviewable: reviewed })
      .then((d) => active && setData(d))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [grade, strand, query, reviewed]);

  const rows = data?.standards || [];
  return (
    <div className="page-wrap">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/">Home</Link> <span aria-hidden="true">/</span> <span>Standards</span>
      </nav>
      <header className="page-head">
        <h1>Missouri ELA standards</h1>
        <p className="muted">Every English Language Arts standard for grades 3 to 12, and which ones SASS reviews.</p>
      </header>

      <div className="toolbar card">
        <label className="field-inline">
          Search
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Code or words" />
        </label>
        <label className="field-inline">
          Grade
          <select value={grade} onChange={(e) => set("grade", e.target.value)}>
            <option value="">Any</option>
            {GRADES.map((g) => (
              <option key={g} value={g}>
                {g}
              </option>
            ))}
          </select>
        </label>
        <label className="field-inline">
          Strand
          <select value={strand} onChange={(e) => set("strand", e.target.value)}>
            <option value="">Any</option>
            {STRANDS.map(([code, name]) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label className="field-inline">
          Reviewed by SASS
          <select value={reviewed} onChange={(e) => set("reviewable", e.target.value)}>
            <option value="">Any</option>
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </label>
      </div>

      <Status loading={!data && !error} error={error}>
        {data && rows.length === 0 && <EmptyState title="No standards match">Try fewer filters.</EmptyState>}
        {rows.length > 0 && (
          <>
            <PageGuide>
              {data.total} {data.total === 1 ? "standard" : "standards"}
              {data.total > rows.length ? `, showing the first ${rows.length}` : ""}. Codes read
              grade.strand.big idea.concept.item, e.g. 9-10.W.3.A.a.
            </PageGuide>
            <div className="table-box">
              <table>
                <thead>
                  <tr>
                    <th>Code</th>
                    <th>Grade</th>
                    <th>Skill</th>
                    <th>Standard</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((s) => (
                    <tr key={s.code}>
                      <td className="mono nowrap">{s.code}</td>
                      <td className="nowrap">{s.grade}</td>
                      <td>
                        {s.concept}
                        <span className="small muted"> · {s.strand}</span>
                      </td>
                      <td className="small">
                        {s.description}
                        {s.sub_expectation ? ` ${s.sub_expectation}` : ""}
                      </td>
                      <td>{s.reviewable && <span className="pill pill-succeeded">Reviewed by SASS</span>}</td>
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
