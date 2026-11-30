import { Link } from "react-router-dom";
import { ConceptStatus, LevelChip, LEVEL_HELP, STATUS_HELP } from "../components/ui.jsx";
import { getUser } from "../api.js";

/**
 * "How SASS works": everything a newcomer needs to read the app without knowing the dataset.
 * Plain words only; every term the screens use is in the glossary at the end.
 */
export default function HelpPage() {
  const isStudent = getUser()?.role === "student";
  return (
    <div className="page-wrap help-page">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/">Home</Link> <span aria-hidden="true">/</span> <span>How SASS works</span>
      </nav>
      <header className="page-head">
        <h1>How SASS works</h1>
        <p className="muted">A two-minute guide for anyone opening SASS for the first time.</p>
      </header>

      {isStudent && (
        <section className="card">
          <h2>For students</h2>
          <p>
            <strong>My progress</strong> shows the writing skills you're working on. <strong>Needs attention</strong>{" "}
            means you needed support on 2 of your last 3 pieces of work; <strong>Secure</strong> means you've got it.
            Only you and your teachers can see this page. The rest of this guide explains the words SASS uses.
          </p>
        </section>
      )}

      <section className="card">
        <h2>What SASS does</h2>
        <p>
          Students write essays. An AI reads each essay and checks it against the state's English standards: the
          list of skills students should have at each grade, like using evidence, organising ideas or grammar. SASS
          then shows the teacher <strong>which students are struggling with which skills</strong>, so they know what
          to reteach and to whom.
        </p>
      </section>

      <section className="card">
        <h2>The data you're looking at</h2>
        <ul>
          <li>
            <strong>All students and essays are made up</strong> for testing. No real student data is used.
          </li>
          <li>
            <strong>Students are shown as codes</strong> like <span className="mono">19b1d6b3</span>, never names.
            SASS never stores names, and never stores the essay text, only what the AI noticed.
          </li>
          <li>
            <strong>English 9, Period 1 and Period 2</strong> are two classes with the same 18 students over 11 weeks
            of essays. Their results are <strong>practice data</strong>: filled in from an answer key to show what
            the app looks like with a full term of work. No AI read them, so the AI's comments there are
            placeholders that start with "Demo data". Use these classes to explore every screen.
          </li>
          <li>
            <strong>Classroom 1.01</strong> has 20 students with one essay each, and starts unreviewed. Open it, go
            to <strong>Students</strong> and click <strong>Review class</strong> to watch the AI read the essays for
            real.
          </li>
        </ul>
        <p className="small muted">Classes with practice data are marked "practice" in the menu on the left.</p>
      </section>

      <section className="card">
        <h2>How to read a skill</h2>
        <p>
          A skill looks like <strong>Revise and Edit</strong> <span className="skill-grade">Grade 8 level</span>{" "}
          <span className="skill-strand">Writing</span>: the skill, the grade level it's checked at, and the area
          (reading, writing or language). Hover over it to see the official standard number, like{" "}
          <span className="mono">8.W.3.A</span>.
        </p>
        <p>
          <strong>Why does a grade 9 class show grade 3–8 skills?</strong> The AI checks each skill at the class's
          grade first. If a student isn't there yet, it checks the same skill a grade lower, and keeps going down
          until it finds the level the student is at. So "Revise and Edit, Grade 7 level" for a grade 9 student
          means they haven't reached grade 7 on that skill yet. Grades 3–5 are also checked one by one, because gaps
          there often cause problems higher up; when the AI links a problem to one of them, the finding says{" "}
          <strong>"Where it may come from"</strong>.
        </p>
      </section>

      <section className="card">
        <h2>Where the skills come from</h2>
        <p>
          Every skill is one of the <strong>Missouri Learning Standards for English Language Arts</strong> (adopted
          in 2016), the official list of what students should be able to do at each grade. SASS uses the 432
          standards for grades 3–12 that can be judged from an essay.
        </p>
        <p>
          Each standard has a number such as <span className="mono">3.L.1.A.e</span>: grade{" "}
          <strong>3</strong>, strand <strong>L</strong> (Language; W is Writing, R/RL/RI are Reading), big idea{" "}
          <strong>1</strong>, skill <strong>A</strong> (Grammar), and part <strong>e</strong>. Many standards are
          split into parts: 3.L.1.A says "apply standard English grammar to:", and part e is{" "}
          <em>"use subject/verb agreement in sentences"</em>. SASS shows that specific part under the skill as{" "}
          <strong>Skill: …</strong>, and the whole standard when you click <strong>What does this standard say?</strong>
        </p>
      </section>

      <section className="card">
        <h2>Try it in four clicks</h2>
        <ol>
          <li>
            Open <Link to="/classrooms/classroom_2.00-control">English 9, Period 1</Link>. The{" "}
            <strong>Overview</strong> shows what to reteach first.
          </li>
          <li>Click a student code under the top skill.</li>
          <li>
            Read the sentence at the top of the student's page: it sums up what they need help with.
          </li>
          <li>
            Open <strong>What the AI flagged</strong> and click a skill to see each problem and the paragraph it came
            from.
          </li>
        </ol>
      </section>

      <section className="card">
        <h2>What the words mean</h2>
        <table className="help-glossary">
          <tbody>
            {["needs_attention", "emerging", "secure", "too_little_evidence"].map((st) => (
              <tr key={st}>
                <th>
                  <ConceptStatus status={st} />
                </th>
                <td>{STATUS_HELP[st]}.</td>
              </tr>
            ))}
            {[0, 1, 2, 3].map((lvl) => (
              <tr key={lvl}>
                <th>
                  <LevelChip level={lvl} />
                </th>
                <td>
                  On one piece of work: {LEVEL_HELP[lvl].charAt(0).toLowerCase() + LEVEL_HELP[lvl].slice(1)}.
                </td>
              </tr>
            ))}
            <tr>
              <th>Thing flagged (finding)</th>
              <td>One problem the AI noticed in an essay, with the paragraph where it saw it. A suggestion for the
                teacher to check, not a grade.</td>
            </tr>
            <tr>
              <th>How sure the AI is</th>
              <td>High, Medium or Low: how confident the AI is about a finding. Check Low ones more carefully.</td>
            </tr>
            <tr>
              <th>Area</th>
              <td>Reading, Writing or Language: the part of English the skill belongs to.</td>
            </tr>
            <tr>
              <th>Direction</th>
              <td>Whether the student is getting better, staying the same or getting worse on a skill over time.</td>
            </tr>
          </tbody>
        </table>
      </section>
    </div>
  );
}
