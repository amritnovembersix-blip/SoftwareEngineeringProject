-- AI summaries and the class analyst (spec 2026-12-03-ai-summaries-and-class-analyst-design.md).
-- PRIVACY: summaries and overviews may hold short quotes of student work (decided 2026-12-01). Full submission
-- text is never stored. Student comments are the student's own words about a summary.
-- IMMUTABILITY: summary, overview and comment rows are append-only; a new version is a new row. The only
-- UPDATEs: assignment_summary.released_at (student rows), and the status fields of class_report, report_student
-- and analyst_question.
-- The analyst's conversation memory (LangGraph checkpointer) creates its own tables at service start.

-- One AI summary of one reviewed submission, for the teacher or for the student.
CREATE TABLE assignment_summary (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id       uuid NOT NULL REFERENCES submission (id),
  student_id          text NOT NULL REFERENCES student (id),
  classroom_id        text NOT NULL REFERENCES classroom (id),
  assignment_id       text NOT NULL REFERENCES assignment (id),
  audience            text NOT NULL CHECK (audience IN ('teacher', 'student')),
  body                text NOT NULL,
  citations           jsonb NOT NULL DEFAULT '[]'::jsonb,          -- standard codes the claims cite
  injection_suspected boolean NOT NULL DEFAULT false,
  injection_segment   integer,
  released_at         timestamptz,                                 -- student rows: when the student can see it
  based_on_id         uuid REFERENCES assignment_summary (id),     -- student rows: the teacher summary
  prompt_version      text NOT NULL,
  model               text,
  created_at          timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT assignment_summary_release_student_only CHECK (audience = 'student' OR released_at IS NULL)
);

CREATE INDEX assignment_summary_student_idx ON assignment_summary (student_id, classroom_id, created_at DESC);
CREATE INDEX assignment_summary_assignment_idx ON assignment_summary (classroom_id, assignment_id);

-- Where a student stands across assignments, written for the teacher. Each version is a new row.
CREATE TABLE student_overview (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id   text NOT NULL REFERENCES student (id),
  classroom_id text NOT NULL REFERENCES classroom (id),
  body         text NOT NULL,
  citations    jsonb NOT NULL DEFAULT '[]'::jsonb,
  source       text NOT NULL CHECK (source IN ('auto', 'teacher_reviewed', 'not_reviewed')),
  mode         text NOT NULL CHECK (mode IN ('rewrite', 'update')),
  based_on_id  uuid REFERENCES student_overview (id),
  report_id    uuid,                                               -- FK added below, after class_report
  created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX student_overview_student_idx ON student_overview (student_id, classroom_id, created_at DESC);

-- A teacher's or student's comment on a summary or an overview.
CREATE TABLE summary_comment (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  target_type text NOT NULL CHECK (target_type IN ('assignment_summary', 'student_overview')),
  target_id   uuid NOT NULL,
  author_role text NOT NULL CHECK (author_role IN ('teacher', 'student')),
  author_id   text NOT NULL,
  body        text NOT NULL,
  for_student boolean NOT NULL DEFAULT false,                       -- teacher instructions for the student summary
  via         text NOT NULL DEFAULT 'ui' CHECK (via IN ('ui', 'analyst')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT summary_comment_for_student_teacher_only CHECK (NOT for_student OR author_role = 'teacher')
);

CREATE INDEX summary_comment_target_idx ON summary_comment (target_type, target_id);

-- One analyst report on one class assignment.
CREATE TABLE class_report (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  classroom_id  text NOT NULL REFERENCES classroom (id),
  assignment_id text NOT NULL REFERENCES assignment (id),
  teacher_id    text NOT NULL REFERENCES teacher (id),
  status        text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed', 'incomplete')),
  steps         jsonb NOT NULL,                                     -- the step snapshot, each with its status
  config_hash   text NOT NULL,
  carried_from  uuid REFERENCES class_report (id),
  opened_at     timestamptz NOT NULL DEFAULT now(),
  closed_at     timestamptz,
  CONSTRAINT class_report_closed_at_matches_status CHECK ((status = 'open') = (closed_at IS NULL))
);

CREATE INDEX class_report_classroom_idx ON class_report (classroom_id, status);
CREATE UNIQUE INDEX class_report_one_open_idx ON class_report (classroom_id) WHERE status = 'open';

ALTER TABLE student_overview ADD CONSTRAINT student_overview_report_fk
  FOREIGN KEY (report_id) REFERENCES class_report (id);

-- The students a report walks through, and the analyst's unconfirmed overview draft for each.
CREATE TABLE report_student (
  report_id  uuid NOT NULL REFERENCES class_report (id),
  student_id text NOT NULL REFERENCES student (id),
  list       text NOT NULL CHECK (list IN ('flagged', 'commenter', 'other')),  -- other: drafted, on no list
  status     text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'discussed', 'skipped')),
  note       text,
  draft_body text,
  draft_mode text CHECK (draft_mode IN ('rewrite', 'update')),
  draft_citations jsonb,
  PRIMARY KEY (report_id, student_id, list)
);

-- A question the analyst has for the teacher.
CREATE TABLE analyst_question (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  report_id  uuid NOT NULL REFERENCES class_report (id),
  student_id text REFERENCES student (id),
  question   text NOT NULL,
  reason     text NOT NULL,
  status     text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'answered', 'dismissed')),
  answer     text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX analyst_question_report_idx ON analyst_question (report_id);
