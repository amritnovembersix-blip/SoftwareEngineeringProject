# Agentic Framework v2: Design

**Status:** draft for review · **Owner:** Justin Keck · **Date:** 2026-10-28
**Depends on:** `2026-10-26-synthetic-data-v2-design.md` (v2 catalog, course folders, `CourseDirLMSClient`)
**Inputs:** professor feedback in `docs/reference/class_feedback/`

## Why

The MVP reviews one essay against grade-level writing standards and saves only weaknesses. The final project
must:
- review every assignment type;
- cover every reviewable standard from grade 3 up to the course grade;
- explain *why* a growth area appears (its lower-grade root, the conditions under which it shows up);
- show strengths;
- save enough for the next spec (class summary, trends, statistics) to run without another LLM pass.

The professor's feedback asks for confidence on every finding, measured accuracy, and trust a teacher can see.
About a month remains, so this spec builds the **structure**, made easy to tune. Accuracy tuning comes after,
driven by the evaluation hooks in §8.

**Differentiator** (from discussion): CoGrader and Brisk score one assignment at a time, and Mastery Connect
tracks standards with cut scores on teacher-built assessments. SASS reviews the work students already submit,
traces a grade-level growth area to its lower-grade root, and (in the next spec) groups students who share it
and tracks whether reteaching worked.

## Decisions carried in from discussion

| # | Decision |
|---|---|
| A1 | **Band reviewers plus a root-cause step** (option c). |
| A2 | Grades 3–5 are judged **per standard**. Grade 6 and up is judged **by progression**: the highest grade met per `strand.bigIdea.concept`, from the sub-expectation wording (option B). |
| A3 | **Multiple choice** uses a deterministic distractor lookup with no LLM. 1 pick is an observation; the finding threshold is a setting, default 2 picks on one standard in one quiz. |
| A4 | **Root cause** is one LLM call that links existing growth areas sharing a cited paragraph, and adds condition, pattern and rationale (option B). |
| A5 | **Wording** (option A): the verdict is `growth_area` (not "weakness"); the level field is `support_level` (not "severity"); labels Approaching / Developing / Beginning; display labels live in one table. |
| A6 | **Settings** come in three tiers: `.env` (deployment), versioned TOML (tuning), teacher/admin settings (TOML defaults plus Postgres overrides with history, via API). |
| A7 | **Strengths for every student:** `meets` is saved for every standard judged; notable strengths are flagged. No data changes. |
| A8 | **Calls are adjustable** for free-tier testing: band profiles, plus limits on tokens per minute and requests per day. No batch pause. |
| A9 | **Not scoring:** SASS never computes a score or a percent-correct. Counts of evidence are allowed. |

## Non-goals and stretch goals

- **Non-goals:** class summary, trends and statistics (next spec, which consumes this output); the full
  evaluation study (repeatability statistics, teacher agreement, time-to-group); team-repo views (a teammate owns
  the final product views; asks go through the RFC); teacher-response UI.
- **Stretch goals** (hooks only, not built):
  - an above-grade **extension check** for students with no growth areas (setting key exists, `true` refused);
  - **LLM tagging of untagged multiple-choice distractors**, once per quiz;
  - **cross-subject strengths** (a `StrengthsSource` Target for other subjects' standard strengths, feeding
    intervention suggestions).

## 1. Architecture and graph flow

```
fetch ─► route_by_type
           ├─ multiple_choice ─► mc_lookup ─────────────────────────────────────────┐
           └─ essay | paragraph | short_answer                                       │
                ─► segment ─► plan_bands ─► band reviewers (parallel, LangGraph Send) │
                ─► merge ─► root_cause (if needed) ─► aggregate ─► verify ───────────┴─► ReviewResult ─► ResultsWriter
```

- **fetch:** as today, plus the assignment's `submission_type`, `items` and `reading_strand`.
- **route_by_type:** branches on `Assignment.submission_type`.
- **segment:** essay and paragraph → paragraphs (existing `html_to_paragraphs`). Short answer → one segment per
  answer, labeled with its item id; the item's prompt is passed as context.
- **plan_bands:** from the course grade G and the active profile in `bands.toml` (§3), the list of reviewers.
  - **Per-standard reviewers** cover grades 3–5: Language, Writing, Reading (R), each limited to grades ≤ G.
  - **Progression reviewers** cover grade 6 to G: Writing, and Reading (RL or RI from `reading_strand`; both
    when it is null).
  - For grade 11–12 courses the progressions simply extend; for courses below grade 6 there are no progression
    reviewers.
- **Band reviewers:** one class, `BandReviewer`, configured by grade range, strands, mode
  (`per_standard` | `progression`), prompt (name and version) and an optional model. Its standards come from a
  `BandScope` Decorator over `StandardsSource` (same pattern as `StrandFilter`). Every standard belongs to
  exactly one reviewer, so merging never conflicts.
  - `per_standard` returns, per standard: verdict, support level (for growth areas), cited segments, a reason of
    12 words or fewer per segment, and a `notable_strength` flag with a note of 40 words or fewer.
  - `progression` returns, per progression: `working_grade` (the highest grade met, or `none` below the band) and
    the same evidence fields. Per-grade verdicts are derived: `meets` at or below the working grade,
    `growth_area` above it. Each growth step gets its own support level (`step_levels`, `progression.v2`); the
    reviewer judges the work against that grade's wording only. Levels are expected to stay the same or rise
    with the grade; when one falls, the group keeps the levels as given and records a `level_inversion:<group>`
    flag (evaluation counts these). Grades whose sub-expectation text is identical (after normalization) are treated as one
    step, so no false grade distinctions are made.
- **mc_lookup:** for each answer, a chosen distractor becomes an observation (`level = "item"`, standard and
  reason taken from the distractor's tags, the reason trimmed to 12 words). A correct answer supports `meets` on
  the item's standard. Findings need `mc_finding_min_picks` picks on one standard. Support level comes from
  picks ÷ items on that standard: ≥ 2/3 Beginning, ≥ 1/3 Developing, otherwise Approaching. Confidence comes
  from the same ratio and the item count. There is no Jev call.
- **root_cause:** runs only if `root_cause_enabled`, and only if at least one growth area at grade 6 or above and
  at least one at grades 3–5 share a cited segment. One call receives those growth areas, their segments and the
  standards' text, plus the condition vocabulary for each concept. It returns links
  `(finding, root_finding, rationale ≤ 40 words)` and, per growth area, `condition`, `pattern`
  (`consistent` | `occasional`) and `skill_state` (`missing` | `misapplied`). Links between findings that don't
  exist or don't share a segment are dropped.
- **aggregate:** observations become findings (growth areas) as today. Verdicts and strengths pass through.
- **verify:** Jev, as today, adds `confidence` to growth areas and notable strengths when `VERIFY=1`.
- **Coexistence:** `REVIEW_PIPELINE=mvp|v2` (default `v2` once built). `full`/`rag` applies only to `mvp`.
  `wiring.build_reviewer` picks the graph.

**Target changes:**
- `Assignment.reading_strand: Literal["RL", "RI"] | None = None`. `CourseDirLMSClient` fills it from the
  curriculum module.
- `ReviewResult` gains `pipeline`, `verdicts: list[Verdict]`, `links: list[FindingLink]`,
  `usage: dict[str, Usage]` (per reviewer), `prompt_versions`, `settings_hash` and `tuning_hash`.
- `Finding` gains `support_level`, `confidence`, `condition`, `pattern` and `skill_state`. The v2 code says
  `growth_area`; the MVP pipeline keeps its internal names.

**Class diagram:** update `docs/sass_agentic_class_diagram.puml` in the same change: `BandReviewer`,
`BandScope`, `RootCauseStep`, `McLookup`, `Verdict` and `FindingLink`, plus the settings types.

## 2. Saved output (migration `V7`)

The rules are unchanged: no student text; findings are never edited after saving; teachers annotate through
`teacher_response`. Every new column is nullable or has a default, so the team backend's current queries keep
working.

| Change | Detail |
|---|---|
| **new `verdict`** | PK `(submission_id, standard_id)`. `verdict` (`meets` / `growth_area` / `not_evident`), `support_level` (only for `growth_area`, with a check), `working_grade smallint`, `notable_strength bool default false`, `strength_note` (≤ 40 words, with a check), `segments smallint[]`, `confidence real`, `reviewer text`. Index `(standard_id, verdict)` |
| **`finding` +** | `support_level`, `confidence`, `condition`, `pattern`, `skill_state`. Growth areas only; strengths are never findings, because the team's Findings page lists every `finding` row |
| **new `finding_link`** | `(finding_id, root_finding_id, rationale ≤ 40 words)`, PK on the pair. A trigger rejects a pair from different submissions |
| **`observation.level`** | also allows `item` and `answer` |
| **`submission` +** | `pipeline`, `submission_type`, `models jsonb`, `prompt_versions jsonb`, `usage jsonb`, `settings_hash`, `tuning_hash` |
| **new `review_setting_override`** | `(id, key, value jsonb, changed_by, changed_at)`. Append-only; the app never updates or deletes |
| **new `display_label`** | `(kind, code, label)`, seeded: verdict `meets` "Meets", `growth_area` "Growth area", `not_evident` "Not evident"; support level `approaching` "Approaching", `developing` "Developing", `beginning` "Beginning"; `notable_strength` "Strength" |

- **Volume:** about 800 submissions × about 350 verdicts ≈ 280k rows.
- **Writing:** `PostgresResultsWriter` writes all of it in the existing single transaction.
- **Schema tests:** `db/tests/verify_schema.sql` gains invariants for the new checks and the trigger.

## 3. Settings

**Deployment (`.env`):** adds `REVIEW_PIPELINE`, `BANDS_PROFILE`, `LLM_TPM` and `LLM_RPD`. Blank means
unlimited for the last two.

**Tuning (`agentic/config/`, versioned):**
- `bands.toml`: `[profiles.full]` and `[profiles.lean]`. Each has `[[...reviewer]]` entries with `id`,
  `grades` (`[3, 5]` or `[6, "course"]`), `strands`, `mode`, `prompt` and an optional `model`.
  - `full`: `3-5-language`, `3-5-writing`, `3-5-reading`, `6+-writing`, `6+-reading`.
  - `lean`: `3-5-all` (per standard) and `6+-all` (progression).
- `conditions.toml`: per concept code, a list of conditions.
- `pricing.toml`: per model id, the price per million input and output tokens. Used by evaluation only.
- `agentic/prompts/<name>.v<N>.md`: prompt templates. A new version is a new file.
- The loader validates everything at startup and fails fast, naming the file and key. `tuning_hash` = SHA-256
  over the active profile, `conditions.toml` and the referenced prompt files.

**Teacher/admin settings:**
- Defaults are in `agentic/config/review-settings.toml`. Each key has `type`, `default`, `min`/`max` or
  `choices`, `description` and `scope = "system"` (`"classroom"` is reserved).
- Keys: `mc_finding_min_picks` (int, 2, 1–10), `root_cause_enabled` (bool, true), `notable_strengths_enabled`
  (bool, true), `extension_check_enabled` (bool, false; `true` gives a 422 "not available" until built).
- **API** (bearer auth, added to `contracts/agentic-api.yaml`):
  - `GET /settings` → `[{key, value, source: default|override, description}]`;
  - `PUT /settings/{key}` with `{value, changed_by}`: validated (422 with the field), then a row is appended;
  - `GET /settings/{key}/history` → rows, newest first.
- **Effective settings** = the TOML defaults plus the latest override per key. A review takes a snapshot at its
  start; `settings_hash` = SHA-256 of that snapshot as canonical JSON.
- `/review-policy` (triggers) is unchanged and separate.

## 4. Cost, rate limits and failure handling

- **Calls per written submission:** 2 (lean profile, no root cause, no Jev) up to 7 (full profile, root cause,
  Jev). Multiple choice makes 0 calls.
- **Usage:** `ChatModel` Adapters report input and output tokens per call (the Gemini Adapter reads them from
  the response; the fake reports estimates). Usage is saved per reviewer.
- **Prompt layout:** the static part first (instructions, then the band's standards), the submission last, so
  provider prompt caching can reuse the prefix.
- **Limiter** (extends `llm/ratelimit.py`, shared per provider and model):
  - requests per minute (existing);
  - **tokens per minute:** waits for budget, estimating characters ÷ 4 before the call and correcting with the
    real usage after;
  - **daily request budget:** when exhausted, no new reviews start. Sweeps leave the remaining submissions
    unclaimed, and the run finishes with `paused: daily_quota` (a new run field); webhook runs report the same.
    The next trigger resumes.
- **429 from the provider:** back off and retry, honoring `Retry-After`. This doesn't count as a band failure.

| Failure | Behavior |
|---|---|
| A band call errors or returns a non-matching schema | 2 retries, then the whole review fails, so no partial verdicts are saved; a later sweep retries |
| A per-standard reply leaves standards out | One follow-up call for those codes. Still missing → no verdict row, plus `Dropped(stage="band:<id>", reason="unjudged")` |
| An unknown code, or a working grade out of range | That entry is dropped and recorded in `Dropped` |
| The root-cause call fails | Saved without links, plus a `Dropped` entry |
| Jev is unavailable | `verification.status = "unavailable"`; confidence stays null |
| Any error text | Exception class name only |

## 4a. Single-review runs

The output shape will likely change once real v2 output is seen. The framework is built so one submission can be
reviewed with chosen options, inspected and compared, without touching config files or the database.

**In scope (production):**
- `ReviewOptions(pipeline, profile, prompt_versions: dict[str, str], root_cause: bool | None, verify: bool | None,
  settings_override: dict)`. Every field defaults to "use the configured value". Sweeps and webhooks pass the
  defaults. `tuning_hash` and `settings_hash` are computed from the effective options, so a test run is never
  mistaken for a configured run.
- `review_one(s, course_id, assignment_id, user_id, options) -> ReviewResult` in `agentic/review/`. The CLI,
  the service and the lab all go through it.
- CLI: `python -m agentic review --course <v> --assignment <file id> --student <hash prefix> [--pipeline]
  [--profile] [--prompt <reviewer>=<version> ...] [--no-root-cause] [--no-verify] [--persist] [--json <path>]`.
  - Without `--persist`, nothing is written to Postgres.
  - `--json` writes the full `ReviewResult` including the trace.
  - The existing `review <student>` form keeps working for 1.0x data.
- `ReviewResult.trace` gains, per reviewer: prompt version, standards count, tokens, seconds and the parsed
  structured reply. The trace lives only in memory and in local JSON files. It is **never persisted to Postgres
  or logged**, because a reply may echo submission text.

**Next phase (lab):**
- A Streamlit "Review one" tab: pick a course, assignment and student; set `ReviewOptions`; view verdicts by
  reviewer, growth areas with root-cause links, strengths, conditions, rationales, tokens and cost; toggle the
  answer key's expected labels alongside.
- Each run saves to `agentic_lab/local/reviews/<timestamp>.json` (git-ignored), and a compare view diffs two runs
  side by side.

## 5. Evaluation hooks (lab)

`python -m agentic_lab evaluate --course <v> [--through-week N] --pipeline mvp|v2 [--profile lean|full]
[--repeat K]` scores reviews against `answer_key/expected/`:
- growth-area precision and recall, exact and concept level, by reviewer and by assignment type;
- support-level confusion;
- `working_grade` vs the answer key's grade derived from `secure_through` (exact, and within 1);
- root-cause links whose two ends belong to the same planted family;
- the strength-contradiction rate;
- unplanted findings that the generator's checker also reported, as their own category;
- calls, tokens and dollars per submission (`pricing.toml`);
- with `--repeat K`, verdict agreement across K runs per standard (the variation baseline).

Submissions that failed the fidelity check are reported separately. Output is JSON plus Markdown, with codes and
counts only.

## 6. Testing

- **Config:** in both profiles, every reviewable standard maps to exactly one reviewer for each course grade
  from 3 to 12. Condition keys are concept codes in the catalog. Referenced prompts exist. Invalid TOML fails
  naming the file and key.
- **Routing and planning:** multiple choice makes 0 chat calls. Short answer gives one segment per answer. Band
  plans are checked for grades 3, 6, 9 and 11, and for `reading_strand` RL, RI and null.
- **Progressions:** a working grade of 7 in a grade-9 course gives grades 6–7 `meets` and grades 8 and 9-10
  `growth_area`. Grades with identical wording collapse into one step.
- **Multiple choice:** 1 pick gives an observation and no finding; 2 picks give a finding. The support-level
  ratio boundaries are tested. Setting the threshold to 3 changes the outcome.
- **Root cause:** skipped with no shared segment; invented links are dropped; skipped when disabled.
- **Failures:** one test per row of the §4 table. Tokens-per-minute and daily-budget tests use a fake clock; the
  429 backoff uses a fake Adapter.
- **Settings API:** GET, PUT and history; 422 on type or range errors and on `extension_check_enabled=true`;
  the snapshot is taken at review start; the hash is stable.
- **Saved output** (`db`): V7 rows; the `finding_link` trigger; seeded labels. A compatibility test runs the team
  backend's current findings query and checks that its results are unchanged and that strengths never appear.
- **Single runs:** `review_one` with a prompt-version override uses that template and yields a different `tuning_hash`; without `--persist` no rows are written (db); `--json` output contains the trace, and the trace never reaches the `ResultsWriter`.
- **Regression:** MVP pipeline tests unchanged. One `live` test runs a slice submission through v2.

## 7. Impact on other layers (RFC update)

- **Database:** migration V7 (additive).
- **Backend:** optional new reads (`verdict`, `finding_link`, `display_label`, new finding columns).
- **API:** `/settings` endpoints; the `paused` run field.
- **Front end:** a teammate can now show confidence, support level, root causes, strengths and settings.

`docs/rfcs/2026-10-26-data-v2-team-impact.md` gets a "Framework v2" section listing these, before it is
shared.

## Open questions

1. **Per-classroom settings scope:** is it needed for the demo, or is system-wide enough? (Ask the teammate who
   owns the views.)
2. **Lean-profile prompt size:** the `3-5-all` reviewer sees about 270 standards. If evaluation shows it
   degrades badly, `lean` may need a third reviewer. This is a tuning change only.
3. **Support level across progression steps (decided 2026-11-02):** the reviewer judges the work against each
   unmet grade's sub-expectation and returns a level per step (`step_levels`; `progression.v2`), so a student
   Approaching at 6 and Beginning at 9-10 can be shown. Levels that fall as the grade rises are checked and
   flagged (`level_inversion`), never rewritten. `support_level` stays as the fallback for steps without an entry
   (the v1 prompt still works: `--prompt 6+-writing=v1`).
