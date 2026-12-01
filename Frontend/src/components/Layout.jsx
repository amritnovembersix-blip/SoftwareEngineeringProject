import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../context/AuthContext.jsx";
import { groupByCourse } from "./courseGroups.js";
import { classPath } from "./ui.jsx";

export { Status } from "./ui.jsx";

const SEEN_KEY = "sass-seen-notifications";

function loadSeen() {
  try {
    return new Set(JSON.parse(localStorage.getItem(SEEN_KEY) || "[]"));
  } catch {
    return new Set();
  }
}

function saveSeen(ids) {
  try {
    localStorage.setItem(SEEN_KEY, JSON.stringify([...ids]));
  } catch {
    /* storage unavailable: the badge just shows again next visit */
  }
}

/** Where a notification takes the teacher. */
export function notificationTarget(n) {
  if (n.kind === "failed_reviews") return classPath(n.classroom_id, "students");
  if (n.kind === "pending_pairs") return classPath(n.classroom_id, "pairs");
  return classPath(n.classroom_id);
}

/**
 * The bell. The server has no read/unread state yet, so "seen" is remembered in this
 * browser by notification id. A seen notification whose count changes gets a new key.
 */
export function NotificationBell() {
  const [items, setItems] = useState(null);
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState(loadSeen);
  const box = useRef(null);
  const location = useLocation();

  useEffect(() => {
    let active = true;
    api
      .notifications()
      .then((rows) => active && setItems(rows))
      .catch(() => active && setItems([]));
    return () => {
      active = false;
    };
  }, [location.pathname]);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => {
      if (box.current && !box.current.contains(e.target)) setOpen(false);
    };
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const key = (n) => `${n.id}:${n.count}`;
  const unseen = (items || []).filter((n) => !seen.has(key(n))).length;

  function toggle() {
    const next = !open;
    setOpen(next);
    if (next && items?.length) {
      const all = new Set([...seen, ...items.map(key)]);
      setSeen(all);
      saveSeen(all);
    }
  }

  return (
    <div className="bell" ref={box}>
      <button
        type="button"
        className="bell-button"
        aria-expanded={open}
        aria-label={unseen ? `Notifications, ${unseen} new` : "Notifications"}
        onClick={toggle}
      >
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
          <path
            d="M12 3a6 6 0 0 0-6 6v3.6L4.3 16a1 1 0 0 0 .9 1.5h13.6a1 1 0 0 0 .9-1.5L18 12.6V9a6 6 0 0 0-6-6Zm-2.5 16a2.5 2.5 0 0 0 5 0"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinejoin="round"
          />
        </svg>
        {unseen > 0 && <span className="bell-badge">{unseen}</span>}
      </button>
      {open && (
        <div className="bell-panel" role="dialog" aria-label="Notifications">
          <div className="bell-head">Needs your attention</div>
          {!items && <p className="small muted bell-empty">Loading…</p>}
          {items && items.length === 0 && <p className="small muted bell-empty">Nothing needs attention right now.</p>}
          {items &&
            items.map((n) => (
              <Link key={n.id} to={notificationTarget(n)} className={`bell-item kind-${n.kind}`} onClick={() => setOpen(false)}>
                <span className="bell-dot" aria-hidden="true" />
                <span>{n.message}</span>
              </Link>
            ))}
        </div>
      )}
    </div>
  );
}

function SideLink({ to, children, end }) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}>
      {children}
    </NavLink>
  );
}

const FILTER_AT = 9; // classes before the sidebar gets a "Find a class" box

/** The class the page is about, from /classrooms/{id}/..., or null. */
const classInPath = (pathname) => {
  const m = /^\/classrooms\/([^/]+)/.exec(pathname);
  return m ? decodeURIComponent(m[1]) : null;
};

function ClassLink({ c }) {
  return (
    <SideLink to={classPath(c.id)}>
      {c.name}
      {c.review_source === "demo" && (
        <span className="side-badge" title="Made-up practice data, not real AI reviews">practice</span>
      )}
    </SideLink>
  );
}

/**
 * A teacher's classes, one collapsible group per course. Open by default: the course of the class
 * being viewed, or the only course. With many classes, a filter box lists matching classes instead.
 */
function TeacherClasses({ classes, currentId }) {
  const [query, setQuery] = useState("");
  const [toggled, setToggled] = useState({}); // course key -> open, once the teacher clicks
  const groups = groupByCourse(classes);
  const currentKey = groups.find((g) => g.classes.some((c) => c.id === currentId))?.key;
  const isOpen = (g) => toggled[g.key] ?? (groups.length === 1 || g.key === currentKey);
  const q = query.trim().toLowerCase();
  const matches = q ? classes.filter((c) => (c.name || "").toLowerCase().includes(q)) : null;

  return (
    <>
      {classes.length >= FILTER_AT && (
        <input
          type="search"
          className="side-search"
          aria-label="Find a class"
          placeholder="Find a class"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      )}
      {matches
        ? matches.length
          ? matches.map((c) => <ClassLink key={c.id} c={c} />)
          : <span className="side-empty">No class matches</span>
        : groups.map((g) => {
            const open = isOpen(g);
            return (
              <div key={g.key} className="side-course" role="group" aria-label={g.label}>
                <button
                  type="button"
                  className="side-course-name side-course-toggle"
                  aria-expanded={open}
                  onClick={() => setToggled((t) => ({ ...t, [g.key]: !open }))}
                >
                  <span aria-hidden="true">{open ? "▾" : "▸"}</span> {g.label}
                  <span className="side-count">{g.classes.length}</span>
                </button>
                {open && g.classes.map((c) => <ClassLink key={c.id} c={c} />)}
              </div>
            );
          })}
    </>
  );
}

/** The principal's view of the school: grade levels (each grade page lists its classes), plus the
 * class being viewed under its grade so it's clear where you are. */
function GradeLevels({ classes, currentId }) {
  const grades = new Map();
  for (const c of classes) {
    if (!grades.has(c.grade_level)) grades.set(c.grade_level, []);
    grades.get(c.grade_level).push(c);
  }
  return [...grades.entries()]
    .sort(([a], [b]) => a - b)
    .map(([grade, list]) => {
      const current = list.find((c) => c.id === currentId);
      return (
        <div key={grade} className="side-grade">
          <SideLink to={`/grades/${grade}`}>
            Grade {grade}
            <span className="side-count">
              {list.length} {list.length === 1 ? "class" : "classes"}
            </span>
          </SideLink>
          {current && (
            <div className="side-sub">
              <ClassLink c={current} />
            </div>
          )}
        </div>
      );
    });
}

export default function Layout({ children }) {
  const navigate = useNavigate();
  const { user, isAdmin, isStudent, logout } = useAuth();
  const [classes, setClasses] = useState([]);
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    if (isStudent) return undefined; // students don't browse classes
    let active = true;
    api
      .classrooms()
      .then((rows) => active && setClasses(rows || []))
      .catch(() => active && setClasses([]));
    return () => {
      active = false;
    };
  }, [isStudent]);

  useEffect(() => setMenuOpen(false), [location.pathname]);
  const currentId = classInPath(location.pathname);

  const displayName = user?.name || user?.email || "Signed in";
  // The stored role stays "admin"; to teachers and principals it means the principal.
  const roleLabel = isAdmin ? "Principal" : isStudent ? "Student" : "Teacher";

  function logOut() {
    logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className={`shell ${menuOpen ? "menu-open" : ""}`}>
      <aside className="side" aria-label="Main navigation">
        <Link to="/" className="side-brand">
          SASS
          <span>Student Academic Support System</span>
        </Link>

        <nav className="side-nav">
          {isStudent ? (
            <SideLink to="/me">My progress</SideLink>
          ) : (
            <SideLink to="/" end>
              Home
            </SideLink>
          )}
          <SideLink to="/help">How SASS works</SideLink>
          <SideLink to="/standards">Standards</SideLink>

          {!isStudent && <div className="side-group">{isAdmin ? "Grade levels" : "My classes"}</div>}
          {!isStudent && classes.length === 0 && <span className="side-empty">No classes yet</span>}
          {!isStudent && isAdmin && <GradeLevels classes={classes} currentId={currentId} />}
          {!isStudent && !isAdmin && <TeacherClasses classes={classes} currentId={currentId} />}

          {classes.length > 0 && <div className="side-group">Analysis</div>}
          {classes.length > 0 && !isAdmin && <SideLink to="/assignments">Assignments</SideLink>}
          {classes.length >= 2 && <SideLink to="/compare">Compare classes</SideLink>}
          {isAdmin && <SideLink to="/review-quality">Review quality</SideLink>}
        </nav>

        <p className="side-foot">Student IDs are anonymous. Essay text is never stored.</p>
      </aside>

      <div className="main">
        <header className="topbar2">
          <button type="button" className="menu-toggle" aria-label="Open menu" onClick={() => setMenuOpen((o) => !o)}>
            ☰
          </button>
          <span className="topbar-spacer" />
          {!isStudent && <NotificationBell />}
          <div className="user-chip">
            <span className="avatar" aria-hidden="true">
              {displayName.trim().charAt(0).toUpperCase()}
            </span>
            <span className="user-text">
              <strong>{displayName}</strong>
              <span>{roleLabel}</span>
            </span>
          </div>
          <button type="button" className="btn btn-sm" onClick={logOut}>
            Log out
          </button>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}