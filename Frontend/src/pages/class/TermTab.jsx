import { useEffect, useMemo, useState } from "react";
import { api, formatWeek } from "../../api.js";
import { WeeklyStackedBars } from "../../components/charts.jsx";
import { EmptyState, PageGuide, SkillName, Status } from "../../components/ui.jsx";

const MAX_ROWS = 30;

/** Darker = more students needing support that week, out of those with evidence. */
function shade(cell) {
  if (!cell) return "none";
  const assessed = cell.meets + cell.approaching + cell.developing + cell.beginning;
  if (!assessed) return "none";
  const share = cell.needing_support / assessed;
  if (share === 0) return "0";
  if (share < 0.25) return "1";
  if (share < 0.5) return "2";
  return "3";
}

// GET /classrooms/{id}/concept-weeks: skills x weeks heatmap, and for one skill, stacked bars
// of how many students were at each level each week ("concept over the term").
export default function TermTab({ ctx }) {
  const { classroomId } = ctx;
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [strand, setStrand] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(null);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    let active = true;
    setData(null);
    api
      .conceptWeeks(classroomId)
      .then((d) => {
        if (!active) return;
        setData(d);
        setSelected(d.skills[0]?.concept_code || null);
      })
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [classroomId]);

  const strands = useMemo(
    () => (data ? [...new Set(data.skills.map((s) => s.strand).filter(Boolean))].sort() : []),
    [data]
  );

  const rows = useMemo(() => {
    if (!data) return [];
    const q = query.trim().toLowerCase();
    return data.skills.filter(
      (s) =>
        (!strand || s.strand === strand) &&
        (!q || s.concept_code.toLowerCase().includes(q) || (s.concept_name || "").toLowerCase().includes(q))
    );
  }, [data, strand, query]);

  const shown = showAll ? rows : rows.slice(0, MAX_ROWS);
  const current = data?.skills.find((s) => s.concept_code === selected);

  return (
    <Status loading={!data && !error} error={error}>
      {data && data.skills.length === 0 && (
        <EmptyState title="No weekly data yet">This fills in once the class analysis has run.</EmptyState>
      )}
      {data && data.skills.length > 0 && (
        <div className="stack-lg">
          <PageGuide>
            Is the class getting better over time? The chart shows one skill week by week; the table below shows every
            skill. Click a skill in the table to chart it.
          </PageGuide>
          {current && (
            <section className="card" aria-labelledby="term-title">
              <h2 id="term-title" className="section-title">
                <SkillName code={current.concept_code} name={current.concept_name} />{" "}
                <span className="muted small">week by week</span>
              </h2>
              <p className="small muted">
                Each bar is one week. The colours show how many students were at each level: blue is at grade level,
                orange needs support. Less orange over time means the class is improving.
              </p>
              <WeeklyStackedBars weeks={data.weeks} cells={current.cells} legend={data.legend} />
            </section>
          )}

          <section className="card" aria-labelledby="heat-title">
            <h2 id="heat-title" className="section-title">Every skill, week by week</h2>
            <div className="toolbar">
              <label className="search">
                <span className="visually-hidden">Search skills</span>
                <input
                  type="search"
                  placeholder="Search for a skill, e.g. grammar"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
              <label className="field-inline">
                Area
                <select value={strand} onChange={(e) => setStrand(e.target.value)}>
                  <option value="">All areas</option>
                  {strands.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </label>
              <span className="small muted">Each number: how many students needed support on that skill that week</span>
            </div>

            <div className="grid-scroll">
              <table className="heat">
                <thead>
                  <tr>
                    <th>Skill</th>
                    {data.weeks.map((w) => (
                      <th key={w} className="num">
                        {formatWeek(w)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {shown.map((s) => (
                    <tr
                      key={s.concept_code}
                      className={s.concept_code === selected ? "selected" : ""}
                      onClick={() => setSelected(s.concept_code)}
                    >
                      <th scope="row">
                        <button
                          type="button"
                          className="btn-link-inline"
                          aria-pressed={s.concept_code === selected}
                          onClick={() => setSelected(s.concept_code)}
                        >
                          <SkillName code={s.concept_code} name={s.concept_name} compact />
                        </button>
                      </th>
                      {s.cells.map((c, i) => (
                        <td
                          key={data.weeks[i]}
                          className={`heat-cell heat-${shade(c)}`}
                          title={
                            c
                              ? `Week of ${formatWeek(data.weeks[i])}: ${c.needing_support} needed support, ${c.meets} at grade level, ${c.approaching} almost there, ${c.too_little_evidence} not enough work yet`
                              : "No data"
                          }
                        >
                          {c ? c.needing_support : ""}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length > MAX_ROWS && (
              <button type="button" className="btn btn-sm" onClick={() => setShowAll((v) => !v)}>
                {showAll ? `Show the first ${MAX_ROWS}` : `Show all ${rows.length} skills`}
              </button>
            )}
            <p className="small muted">
              Darker orange means more of the class needed support that week. Skills with the most students needing
              support right now are at the top.
            </p>
          </section>
        </div>
      )}
    </Status>
  );
}