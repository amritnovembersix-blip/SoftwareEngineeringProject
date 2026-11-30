import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";

/** FR10: a short usage guide the first time each account opens SASS (remembered in this browser). */
const STEPS = {
  student: [
    "My progress shows the writing skills you're working on, from the Missouri standards.",
    "Needs attention means you needed support on 2 of your last 3 pieces of work. Secure means you've got it.",
    "Flagged this term lists what the AI noticed in your essays, grouped by skill. Strengths shows what you do well.",
  ],
  teacher: [
    "Home shows each class and how many students need attention.",
    "Open a class to see what to reteach first, every student, and their work by assignment.",
    "Peer tutoring suggests pairs; nothing happens until you approve one.",
    "Open a student to see their skills, what the AI flagged, and to schedule a meeting.",
  ],
  admin: [
    "Home shows the whole school: classes, students needing attention, and how each grade is doing.",
    "Grade comparison puts every class in a grade side by side.",
    "You can open any class or student, the same way a teacher does.",
  ],
};

const key = (id) => `sass-guide-seen-${id}`;

function seen(id) {
  try {
    return localStorage.getItem(key(id)) === "1";
  } catch {
    return false;
  }
}

export default function FirstLoginGuide() {
  const { user, role } = useAuth();
  const [open, setOpen] = useState(() => Boolean(user?.id !== undefined && !seen(user.id)));
  if (!open || !STEPS[role]) return null;

  function close() {
    try {
      localStorage.setItem(key(user.id), "1");
    } catch {
      /* storage unavailable: the guide shows again next visit */
    }
    setOpen(false);
  }

  return (
    <div className="guide-backdrop">
      <div className="guide card" role="dialog" aria-modal="true" aria-labelledby="guide-title">
        <h2 id="guide-title">Welcome to SASS</h2>
        <ol>
          {STEPS[role].map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ol>
        <p className="small muted">
          You can read this again any time under <Link to="/help" onClick={close}>How SASS works</Link>.
        </p>
        <button type="button" className="btn btn-primary" onClick={close}>
          Got it
        </button>
      </div>
    </div>
  );
}
