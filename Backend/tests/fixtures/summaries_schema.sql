-- TEST FIXTURE ONLY. Not a migration.
--
-- The real tables come from the agentic side's migration (spec 2026-12-03, "Data"; Justin owns it).
-- Until that migration lands, the backend tests create these tables from the spec's column lists so
-- the summaries and analyst endpoints can be tested. Every statement is IF NOT EXISTS, so once the
-- real migration has run this file changes nothing. If the real column names differ, the tests fail,
-- which is the signal to update the backend queries.

CREATE TABLE IF NOT EXISTS assignment_summary (
  id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id       uuid        NOT NULL REFERENCES submission (id),
  audience            text        NOT NULL CHECK (audience IN ('teacher', 'student')),
  body                text        NOT NULL,
  citations           jsonb       NOT NULL DEFAULT '[]',
  injection_suspected boolean     NOT NULL DEFAULT false,
  released_at         timestamptz,
  prompt_version      text,
  model               text,
  created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS class_report (
  id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  classroom_id text        NOT NULL REFERENCES classroom (id),
  assignment_id text       NOT NULL REFERENCES assignment (id),
  teacher_id   text        NOT NULL REFERENCES teacher (id),
  status       text        NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed', 'incomplete')),
  steps        jsonb       NOT NULL DEFAULT '[]',
  config_hash  text,
  carried_from uuid        REFERENCES class_report (id),
  opened_at    timestamptz NOT NULL DEFAULT now(),
  closed_at    timestamptz
);

CREATE TABLE IF NOT EXISTS student_overview (
  id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id   text        NOT NULL REFERENCES student (id),
  classroom_id text        NOT NULL REFERENCES classroom (id),
  body         text        NOT NULL,
  citations    jsonb       NOT NULL DEFAULT '[]',
  source       text        NOT NULL CHECK (source IN ('auto', 'teacher_reviewed', 'not_reviewed')),
  mode         text        CHECK (mode IN ('rewrite', 'update')),
  based_on_id  uuid        REFERENCES student_overview (id),
  report_id    uuid        REFERENCES class_report (id),
  created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS summary_comment (
  id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  target_type text        NOT NULL CHECK (target_type IN ('assignment_summary', 'student_overview')),
  target_id   uuid        NOT NULL,
  author_role text        NOT NULL CHECK (author_role IN ('teacher', 'student')),
  author_id   text        NOT NULL,
  body        text        NOT NULL,
  for_student boolean     NOT NULL DEFAULT false,
  via         text        NOT NULL DEFAULT 'ui' CHECK (via IN ('ui', 'analyst')),
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS report_student (
  report_id  uuid NOT NULL REFERENCES class_report (id),
  student_id text NOT NULL REFERENCES student (id),
  list       text NOT NULL CHECK (list IN ('flagged', 'commenter')),
  status     text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'discussed', 'skipped')),
  note       text,
  PRIMARY KEY (report_id, student_id, list)
);

CREATE TABLE IF NOT EXISTS analyst_question (
  id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  report_id  uuid        NOT NULL REFERENCES class_report (id),
  student_id text        REFERENCES student (id),
  question   text        NOT NULL,
  reason     text,
  status     text        NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'answered', 'dismissed')),
  answer     text,
  created_at timestamptz NOT NULL DEFAULT now()
);
