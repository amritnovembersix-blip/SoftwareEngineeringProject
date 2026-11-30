-- Backend additions on top of 001_app_user.sql: student accounts (FR8), teacher meetings (FR6),
-- and assignment details the LMS sync does not carry (unit and focus standards). Safe to run twice.
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f Backend/migrations/002_backend_additions.sql

-- Student accounts (FR8): a student account links to its `student` row.
ALTER TABLE app_user ADD COLUMN IF NOT EXISTS student_id text REFERENCES student (id);
ALTER TABLE app_user DROP CONSTRAINT IF EXISTS app_user_role_check;
ALTER TABLE app_user DROP CONSTRAINT IF EXISTS app_user_check;
ALTER TABLE app_user DROP CONSTRAINT IF EXISTS app_user_role_link;
ALTER TABLE app_user ADD CONSTRAINT app_user_role_check CHECK (role IN ('teacher', 'admin', 'student'));
-- a teacher account has only a teacher row, a student account only a student row, an admin neither
ALTER TABLE app_user ADD CONSTRAINT app_user_role_link
  CHECK ((role = 'teacher') = (teacher_id IS NOT NULL) AND (role = 'student') = (student_id IS NOT NULL));

-- Teacher meetings with a student (FR6, teacher side). Notes are short teacher notes, never student work.
CREATE TABLE IF NOT EXISTS meeting (
  id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  classroom_id text        NOT NULL REFERENCES classroom (id),
  student_id   text        NOT NULL REFERENCES student (id),
  teacher_id   text        NOT NULL REFERENCES teacher (id),
  concept_code text,
  starts_at    timestamptz NOT NULL,
  note         text        NOT NULL DEFAULT '' CHECK (char_length(note) <= 200),
  status       text        NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'cancelled')),
  created_by   text        NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS meeting_classroom_starts_idx ON meeting (classroom_id, starts_at);

-- Assignment details the LMS sync doesn't carry: the unit (module) and the teacher's focus standards
-- (concept codes, e.g. 9-10.RL.1.A). Filled from a lab curriculum by scripts/load_assignment_info.py.
CREATE TABLE IF NOT EXISTS assignment_info (
  assignment_id text   PRIMARY KEY REFERENCES assignment (id),
  module        text,
  targets       text[] NOT NULL DEFAULT '{}'
);
