-- An observation's reason may run 1 to 20 words (was 12). The reviewers' working limit is a profile setting
-- (reason_words in agentic/config/bands.toml, 12 by default); this ceiling is the fixed privacy backstop: a short
-- reason in the reviewer's own words, never student text. Widening only: every existing row still passes.
ALTER TABLE observation DROP CONSTRAINT observation_reason_check;
ALTER TABLE observation ADD CONSTRAINT observation_reason_check CHECK (word_count(reason) BETWEEN 1 AND 20);
COMMENT ON COLUMN observation.reason IS 'A short reason, 1 to 20 words (the profile''s reason_words, never more); never student text.';
