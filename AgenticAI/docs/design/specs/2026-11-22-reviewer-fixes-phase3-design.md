# Reviewer fixes, Phase 3: scope by assignment type, a matching answer key

Status: implemented, 2026-11-22 (evaluation: `docs/evaluations/2026-11-22-reviewer-fixes-phase3-baseline-2.00-control-wk3.md`). Parent design: `docs/superpowers/specs/2026-11-18-reviewer-fixes-design.md`
(Phase 3 outline). Findings: R2 and R7 in `docs/evaluations/2026-11-18-v2-reviewer-prompt-audit-findings.md`.
Branch `feat/reviewer-fixes-phase3`, cut from `fix/root-cause-band-conditions` (Phase 2, lab PR #24).

## Why

The reviewer judges paragraphs and short answers on "Review, revise, and edit" (grade 6+ W.3.A), a process the
work can't show, and the 2.00 answer key plants W.3.A for every conventions gap (agreement, mechanics, sentence
boundaries). In weeks 1-3, 352 of 768 planted codes are grade 6+ W.3.A. The MLS treats conventions as grade 3-5
Language skills, mastered by grade 6. So both the reviewer and the key should judge a paragraph's conventions
against grade 3-5 L, and the measured precision and recall should reflect that.

## Goals

- Paragraphs and short answers are never judged on Revise and Edit (grade 6+ W.3.A, grade 3-5 W.1.C).
- The reviewer sees each standard's concept and full MLS description, not a bare sub-expectation.
- Essays are reviewed as final revised drafts.
- The 2.00 key matches: no Revise and Edit on paragraphs and short answers; conventions planted at grade 3-5 L.
- A new baseline on the new key.

## Non-goals and anti-goals

- No new essays or model calls to rebuild the key; the essay text stays as generated.
- `graded`, `full` and `lean` don't change (prompts, conditions, hash `adc1e31b...` pinned).
- No cross-grade concept map in production: once paragraphs stop carrying W.3.A, nothing there needs one (R7 is
  handled in the lab).
- Anti-goal: a scoring change that quietly inflates the numbers. Lenient matching is used only for the fallback slots
  below and is reported on its own line.

## Decided (Justin, 2026-11-22)

1. **Fallback (a):** where dropping Revise and Edit leaves a family with no planted code on a submission, the key
   plants the family's highest grade 3-5 codes, so a correct reviewer flag is a hit, not a false positive.
2. **As one "any of" slot (option 2):** one slot per family per submission, listing those codes. It counts as one
   plant; it is a hit if any of its codes is flagged; flagging a second code of the same slot is not a false
   positive. Only fallback cases use slots; every other plant stays exact.
3. **Scope rule lives in the profile's tuning file (option 1)**, for `supervised` only.

## Approaches considered (scope rule)

| | Approach | Trade-off |
|---|---|---|
| **1 (chosen)** | Per-type exclusions in `bands.toml`, applied where reviewer standards are picked | Deterministic, versioned with the tuning, per profile |
| 2 | Let the planner decide by type | A model call: can drift between runs; skips whole reviewers, not concepts |
| 3 | Hard-code in `scope.py` | Every profile gets it; changing it means a code change |

## Design

### Production (`agentic/`)

**Scope by type.**
- A profile may carry `exclude_by_type`, a table from submission type to concept keys in the conditions-key style
  (`"6+:W.3.A"`, `"3-5:W.1.C"`, or a plain `"W.1.C"` for every band). `supervised`:
  `paragraph = ["6+:W.3.A", "3-5:W.1.C"]`, `short_answer = ["6+:W.3.A", "3-5:W.1.C"]`; `essay` and
  `multiple_choice` absent (nothing excluded). Validated on load: type names and key shapes, like `conditions`.
- The `plan` node in `review/v2/graph.py` removes matching standards from each band's list using
  `Assignment.submission_type` and a code's band (the Phase 2 `conditions_for` rule: `6+` for grade 6 and up). Each
  removed standard gets a `not_evident` verdict with `reviewer="scope"`, recorded like the planner's skips.
- A band left with no standards doesn't run.
- `exclude_by_type` is part of the profile, so it enters the tuning hash; other profiles don't set it and keep
  their hashes.

**Prompts `per_standard.v6` and `progression.v6`** (from v5):
- Each standard line shows the concept and the full text: `- CODE | Concept: <concept> | <MLS description>
  <sub-expectation>` (the grade 6+ search lines today show `sub_expectation or description` only).
- A `$work` line states the kind of work. For an essay: "This is the student's final revised version." For a
  paragraph or short answer: "This is a single draft, not a revised piece." The renderer always passes `work`;
  older templates have no `$work` placeholder and render unchanged.
- `supervised` moves to v6. Earlier versions stay in the repo.

### Lab (`agentic_lab/`)

**Answer key.**
- `synth/evidence.py` `evidenced()`: for `paragraph` and `short_answer`, drop grade 6+ W.3.A and grade 3-5 W.1.C
  codes. Essays unchanged.
- **Fallback slots:** for each skill family (`data/synthetic/skill_families.json`) that had at least one code in the
  submission's levels and has none left after the drop, add a slot: the family's codes at its highest grade 3-5
  step, filtered by the same evidenced rule, with the dropped codes' highest level. A family with no grade 3-5 code
  gets no slot.
- `answer_key.py` `ExpectedRow` gains `any_of: list[AnyOf] = []`, `AnyOf = {family: str, codes: list[str],
  level: int}`. `weaknesses` keeps its meaning, so readers that ignore slots (`fill_demo`, `study`, `demo_view`,
  `analytics_lab`, `review_runs`) keep working; they just don't see slot plants (accepted; the demo fills from
  exact plants).
- **Rebuild in place, no model calls:** a `rebuild-key` lab command (or a `generate-course --key-only` flag; the
  builder's call) rewrites `answer_key/expected/*.jsonl` for both 2.00 courses from the plan. Submissions,
  `fidelity.jsonl` and `students.jsonl` are untouched. The old key stays in git history.

**Evaluation (`eval_v2.py`).**
- A slot is one plant: a hit if any of its codes is reported as a growth area, a miss otherwise. Its codes are never
  false positives on that submission. Exact and concept P/R include slots; a new report line gives slot hits
  (`slots: hit n of m`) so their share is visible.
- **Chain flags use skill families** (R7, lab side): an unplanted growth area is a chain flag when it shares a
  family with a planted code (or a slot code) at another grade. Offsets and the below-by-strand split stay. The
  "W.1.A/W.2.A/W.3.A may join different skills" note is removed.

### Measuring

- New baseline, same slice as Phase 1: control, weeks 1-3, 6 students, `--profile supervised`. Two by-stage runs
  (A, B) for the mean and repeat spread, plus week 1 `--repeat 2` for agreement. About 2.5 hours, ~$9.
- `--baseline-log` against an earlier flag log is no longer meaningful (the key changed); the by-stage table starts at
  the reviewers.
- No bars: this is a baseline. The note reports the Phase 1 bars' measures (concept P/R, agreement, spread) and,
  for orientation only, the old key's numbers rescored on the new key from run E's flag log.

## Left to the builder

- Command name for the key rebuild.
- Exact wording of the `$work` lines beyond the two given.
- Where the scope filter helper lives (`scope.py` next to `conditions_for` is the obvious place).

## Builder check (self, no subagent)

- *Do excluded standards still reach the trace and the writer?* Yes, as `not_evident` with `reviewer="scope"`, the
  same path as planner skips.
- *Organization slots land on grade 5 W codes, which the planner usually skips.* Accepted: those slots will often be
  misses, and that is a planner finding for later, visible in the slot line.
- *Multiple choice?* Not reviewed by the bands, so `exclude_by_type` doesn't apply.
