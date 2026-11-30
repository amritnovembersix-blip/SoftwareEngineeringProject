-- The full Missouri Learning Standards corpus for ELA (agentic/standards/curr-mls-standards-ela-2-12-sboe-2016.xlsx,
-- 539 rows) as a reference for people: a standards page searchable by grade, strand and code (team issue #41).
-- The review keeps using `standard` (the reviewable subset, with embeddings); this table has no embeddings and
-- nothing references it. Loaded by `python -m agentic load-standards --reference`.

CREATE TABLE standard_reference (
  code            text PRIMARY KEY,              -- e.g. 3.L.1.A.a
  grade           text NOT NULL,                 -- spreadsheet label: '3' .. '8', '9 to 10', '11 to 12'
  grade_min       smallint NOT NULL,
  grade_max       smallint NOT NULL,
  strand_code     text NOT NULL,                 -- R, RL, RI, RF, W, L, SL
  strand          text NOT NULL,
  big_idea        text,
  concept         text,
  description     text NOT NULL,
  sub_expectation text,
  CONSTRAINT standard_reference_grade_range CHECK (grade_min BETWEEN 0 AND 12 AND grade_max BETWEEN grade_min AND 12)
);

CREATE INDEX standard_reference_grade_strand_idx ON standard_reference (grade_min, strand_code);

-- What a standards page reads: every state standard, and whether SASS reviews student work against it.
-- `reviewable` is computed, so it can't drift from the loaded review subset.
CREATE VIEW standard_catalog AS
SELECT r.*, EXISTS (SELECT 1 FROM standard s WHERE s.code = r.code) AS reviewable
FROM standard_reference r;
