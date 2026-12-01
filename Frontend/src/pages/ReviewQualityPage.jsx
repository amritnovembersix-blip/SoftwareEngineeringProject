import { useEffect, useState } from "react";
import { api } from "../api.js";
import { PageGuide, StatCard, Status } from "../components/ui.jsx";

// Teacher answers: one fixed color each (validated as a set: lightness, chroma, colorblind separation).
const STANCE = [
  ["agree", "Agree", "var(--lvl0)"],
  ["disagree", "Disagree", "var(--lvl3)"],
  ["dismiss", "Dismiss", "var(--series0)"],
];
const HIGH = 0.8; // a finding is High confidence from here (the API's rule)
const MIN_ANSWERS = 5; // a skill needs this many answers before it's placed in the quadrant

/** Where a skill sits: average AI confidence (High or not) by whether teachers mostly agreed. */
export function quadrantOf(s) {
  if (!s.answered || s.answered < MIN_ANSWERS || s.avg_confidence == null) return null;
  const sure = s.avg_confidence >= HIGH;
  const agreed = s.agree / s.answered >= 0.5;
  if (sure) return agreed ? "trusted" : "overconfident";
  return agreed ? "underconfident" : "unreliable";
}

const QUADRANTS = {
  overconfident: ["Overconfident", "The AI is sure, but teachers disagree. Tune these first."],
  unreliable: ["Unreliable", "The AI is unsure, and teachers disagree."],
  underconfident: ["Underconfident", "Teachers agree more than the AI's confidence suggests."],
  trusted: ["Trusted", "The AI is sure, and teachers agree."],
};

const pct = (n, d) => (d ? Math.round((100 * n) / d) : 0);

/** One confidence level: a bar split by how teachers answered its findings. */
function CalibrationRow({ level }) {
  const label = `${level.label} confidence: ${level.agree} agree, ${level.disagree} disagree, ${level.dismiss} dismiss of ${level.answered} answered (${level.findings} findings)`;
  return (
    <div className="calib-row">
      <div className="calib-head">
        <strong>{level.label}</strong>
        <span className="small muted">
          {level.answered} of {level.findings} answered
        </span>
      </div>
      {level.answered === 0 ? (
        <p className="small muted calib-empty">No teacher answers yet</p>
      ) : (
        <div className="calib-bar" role="img" aria-label={label} title={label}>
          {STANCE.map(([key, name, color]) =>
            level[key] ? (
              <span
                key={key}
                className="calib-seg"
                style={{ width: `${(100 * level[key]) / level.answered}%`, background: color }}
                title={`${name}: ${level[key]} of ${level.answered}`}
              />
            ) : null
          )}
        </div>
      )}
      <span className="calib-rate">{level.answered ? `${pct(level.agree, level.answered)}% agree` : "—"}</span>
    </div>
  );
}

/** Skills by average AI confidence (x) and teacher agreement (y); bubble size = findings. */
function TrustQuadrant({ skills }) {
  const placed = skills.filter((s) => quadrantOf(s));
  const W = 900; // wide, so the chart fills its card without growing too tall
  const H = 400;
  const m = { l: 56, r: 16, t: 16, b: 44 };
  const x0 = 0.5;
  const x = (v) => m.l + ((Math.min(Math.max(v, x0), 1) - x0) / (1 - x0)) * (W - m.l - m.r);
  const y = (v) => H - m.b - v * (H - m.t - m.b);
  const max = Math.max(1, ...placed.map((s) => s.findings));
  const r = (n) => 5 + 13 * Math.sqrt(n / max);
  const labelled = new Set([...placed].sort((a, b) => b.findings - a.findings).slice(0, 3).map((s) => s.concept_name));
  const summary = placed
    .map((s) => `${s.concept_name}: confidence ${s.avg_confidence.toFixed(2)}, ${pct(s.agree, s.answered)}% agree`)
    .join("; ");

  if (!placed.length) {
    return <p className="notice">No skill has {MIN_ANSWERS} teacher answers yet, so nothing can be placed.</p>;
  }
  return (
    <svg
      className="quadrant"
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={`Trust quadrant. ${summary}`}
    >
      {/* quadrant backgrounds and corner names */}
      <rect x={x(HIGH)} y={y(1)} width={x(1) - x(HIGH)} height={y(0.5) - y(1)} className="quad-good" />
      <rect x={x(HIGH)} y={y(0.5)} width={x(1) - x(HIGH)} height={y(0) - y(0.5)} className="quad-warn" />
      {/* names next to the 50% line, away from the crowded top corners */}
      <text x={x(1) - 6} y={y(0.5) - 8} textAnchor="end" className="quad-name">Trusted</text>
      <text x={x(1) - 6} y={y(0.5) + 18} textAnchor="end" className="quad-name">Overconfident</text>
      <text x={m.l + 6} y={y(0.5) - 8} className="quad-name">Underconfident</text>
      <text x={m.l + 6} y={y(0) - 8} className="quad-name">Unreliable</text>
      {/* axes */}
      {[0.5, 0.6, 0.7, 0.8, 0.9, 1].map((v) => (
        <g key={v}>
          <line x1={x(v)} x2={x(v)} y1={y(0)} y2={y(0) + 4} className="quad-axis" />
          <text x={x(v)} y={y(0) + 16} textAnchor="middle" className="quad-tick">
            {v.toFixed(1)}
          </text>
        </g>
      ))}
      {[0, 0.25, 0.5, 0.75, 1].map((v) => (
        <g key={v}>
          <line x1={m.l - 4} x2={W - m.r} y1={y(v)} y2={y(v)} className="quad-grid" />
          <text x={m.l - 8} y={y(v) + 4} textAnchor="end" className="quad-tick">
            {v * 100}%
          </text>
        </g>
      ))}
      <line x1={x(HIGH)} x2={x(HIGH)} y1={y(1)} y2={y(0)} className="quad-split" />
      <line x1={m.l} x2={W - m.r} y1={y(0.5)} y2={y(0.5)} className="quad-split" />
      <text x={(m.l + W - m.r) / 2} y={H - 6} textAnchor="middle" className="quad-title">
        Average AI confidence (High from 0.8)
      </text>
      <text transform={`translate(14 ${(m.t + H - m.b) / 2}) rotate(-90)`} textAnchor="middle" className="quad-title">
        Teachers agreed
      </text>
      {/* skills, biggest first so small ones stay on top */}
      {[...placed]
        .sort((a, b) => b.findings - a.findings)
        .map((s) => {
          const cx = x(s.avg_confidence);
          const cy = y(s.agree / s.answered);
          return (
            <g key={s.concept_name}>
              <circle cx={cx} cy={cy} r={r(s.findings)} className="quad-dot">
                <title>
                  {`${s.concept_name}: average confidence ${s.avg_confidence.toFixed(2)}, teachers agreed with ${s.agree} of ${s.answered} answered (${s.findings} findings)`}
                </title>
              </circle>
              {labelled.has(s.concept_name) && (
                <text
                  x={cx > W * 0.7 ? cx - r(s.findings) - 4 : cx + r(s.findings) + 4}
                  y={cy + 4}
                  textAnchor={cx > W * 0.7 ? "end" : "start"}
                  className="quad-label"
                >
                  {s.concept_name}
                </text>
              )}
            </g>
          );
        })}
    </svg>
  );
}

/**
 * The principal's view of how well the AI review works: how sure it is, how teachers answered it,
 * and where the two meet (calibration by confidence level, and a trust quadrant by skill).
 */
export default function ReviewQualityPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [classes, setClasses] = useState([]);
  const [classroomId, setClassroomId] = useState("");

  useEffect(() => {
    api.classrooms().then((c) => setClasses(c || [])).catch(() => setClasses([]));
  }, []);

  useEffect(() => {
    let active = true;
    setData(null);
    api
      .reviewQuality(classroomId || undefined)
      .then((d) => active && setData(d))
      .catch((e) => active && setError(e));
    return () => {
      active = false;
    };
  }, [classroomId]);

  const byQuadrant = (q) => (data?.skills || []).filter((s) => quadrantOf(s) === q);
  const low = data?.confidence.find((c) => c.label === "Low");

  return (
    <div className="page-wrap">
      <header className="page-head">
        <h1>Review quality</h1>
        <p className="muted">How sure the AI reviewer is, and whether teachers agree with it.</p>
      </header>
      <div className="toolbar card">
        <label className="field-inline">
          Class
          <select value={classroomId} onChange={(e) => setClassroomId(e.target.value)}>
            <option value="">Every class</option>
            {classes.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Status loading={!data && !error} error={error}>
        {data && (
          <div className="stack-lg">
            {data.simulated_answers > 0 && (
              <p className="notice">
                {data.simulated_answers} of the {data.answered} teacher answers are simulated: an AI teacher (a different
                model from the reviewer) read the synthetic essays and answered the findings. They're marked [LLM
                teacher].
              </p>
            )}
            <section className="stat-row" aria-label="Totals">
              <StatCard label="Findings" value={data.findings} hint="on current work" />
              <StatCard label="Answered by teachers" value={`${data.answered} of ${data.findings}`} hint="agree, disagree or dismiss" />
              <StatCard
                label="Teachers agreed"
                value={data.answered ? `${pct(data.stances.agree, data.answered)}%` : "—"}
                hint={`${data.stances.agree} of ${data.answered} answers`}
                tone="ok"
              />
              <StatCard label="Low confidence" value={low?.findings ?? 0} hint="findings the AI wasn't sure about" tone="warn" />
            </section>

            <section className="card stack" aria-labelledby="calib-title">
              <h2 id="calib-title" className="section-title">Does confidence mean something?</h2>
              <p className="small muted">
                For each confidence level, how teachers answered its findings. If the AI's confidence is honest, High
                findings get the most agreement.
              </p>
              <p className="legend">
                {STANCE.map(([key, name, color]) => (
                  <span key={key} className="legend-item">
                    <span className="legend-swatch" style={{ background: color }} aria-hidden="true" />
                    {name}
                  </span>
                ))}
              </p>
              {data.confidence.map((c) => (
                <CalibrationRow key={c.label} level={c} />
              ))}
            </section>

            <section className="card stack" aria-labelledby="quad-title">
              <h2 id="quad-title" className="section-title">Trust quadrant by skill</h2>
              <PageGuide>
                Each circle is a skill (all grade levels together): further right, the AI is surer; higher, teachers
                agreed more. Bigger circles have more findings. Skills need {MIN_ANSWERS} teacher answers to appear. Hover
                a circle for its numbers.
              </PageGuide>
              <TrustQuadrant skills={data.skills} />
            </section>

            <div className="quad-lists">
              {Object.entries(QUADRANTS).map(([q, [title, what]]) => {
                const list = byQuadrant(q);
                return (
                  <section key={q} className={`card quad-card quad-card-${q}`} aria-label={`${title} skills`}>
                    <div className="quad-card-head">
                      <h3 className="section-title">{title}</h3>
                      <span className="quad-count">{list.length}</span>
                    </div>
                    <p className="small muted quad-what">{what}</p>
                    {list.length === 0 ? (
                      <p className="small muted">No skills here.</p>
                    ) : (
                      <table className="quad-table">
                        <thead>
                          <tr>
                            <th>Skill</th>
                            <th className="num" title="Average AI confidence on this skill's findings">Confidence</th>
                            <th className="num" title="Teacher answers that agreed">Agreed</th>
                          </tr>
                        </thead>
                        <tbody>
                          {list.map((s) => (
                            <tr key={s.concept_name}>
                              <td>{s.concept_name}</td>
                              <td className="num">{s.avg_confidence.toFixed(2)}</td>
                              <td className="num nowrap">
                                {pct(s.agree, s.answered)}%{" "}
                                <span className="muted small">
                                  ({s.agree} of {s.answered})
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </section>
                );
              })}
            </div>
          </div>
        )}
      </Status>
    </div>
  );
}
