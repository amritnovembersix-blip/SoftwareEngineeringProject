# One visibility record for planting and review (design)

**Status:** draft for Justin's approval, 2026-11-27. Part of step 2 of `docs/superpowers/plans/2026-11-25-data-rework.md`.

## Why

- **The problem:** which assignment types can show a standard is kept in three places that disagree:
  - the writer's `evidenced()`, which plants everything;
  - the answer key's `SINGLE_DRAFT_EXCLUDED`;
  - the review's `exclude_by_type` in `bands.toml`.
- **The effect:** 3,353 of 5,695 planted slots are in an assignment type Justin's review says can't show them.
- **The goal:** Justin's reviewed worksheet becomes one record, and everything reads it. A fault is planted only where
  the assignment type can show it. The key lists exactly what was planted. Later, the review judges a standard only
  where the type can show it.

## Goals

- **One file says, per standard:**
  - whether it is reviewed at all;
  - whether it may be planted;
  - which of the four assignment types can show it;
  - which review rules apply.
- **The planter and the answer key read it,** so mismatch types 1 and 2 (in the essay but not the key; in the key but
  not visible) can't happen again.
- **A check fails** when a curriculum file targets or asks about a standard its type can't show. This would have
  caught a21's RI.3.A question.

## Non-goals

- **Changing the review now.** The review's scope step reads the same file in a later step; this design only fixes its
  format so that change is small. `exclude_by_type` stays until then.
- **Regenerating submissions.** That is step 3.
- **Reviewer prompt changes** for depth, mastery and final draft. Those are prompt versions, made later.

## Anti-goals

- **A second hand-kept list,** in any form. If two places still decide visibility, this has failed.
- **Visibility inferred by a model.** It is Justin's judgment, kept as data.

## Approaches

| | Approach | Trade-off |
|---|---|---|
| A | A new `visibility.csv` beside `reviewability-v2.csv` | Simple, but two standards files keyed by the same code that can drift. |
| **B (recommended)** | **Extend `reviewability-v2.csv` with the new columns** | One row per standard holds everything. Drops become `reviewable=false`, which the existing `build-standards` and `load-standards` already handle. It needs a reader change and a one-time conversion. |
| C | Read Justin's worksheet directly | No conversion, but the worksheet is a review artifact: free-text notes, run statistics, typo-prone statuses. Code would parse prose. |

## Design (approach B)

### The file

**`agentic/standards/reviewability-v2.csv` gains these columns:**

| Column | Values | From the worksheet |
|---|---|---|
| `code`, `reviewable`, `reason` | as today | `drop` sets `reviewable=false`, with reason `dropped in review 2026-11-27` |
| `plant` | `true` / `false` | `change` sets false, as does every row where `reviewable=false`; otherwise true |
| `multiple_choice`, `short_answer`, `paragraph`, `essay` | `true` / `false` | `ok_<type>`; blank means false |
| `rules` | space-separated tags, or blank | from the notes and statuses (below) |

**Rule tags.** Each one is a reviewer rule. Some also change planting.

| Tag | Meaning | Planting |
|---|---|---|
| `assignment` | Judged only when the assignment calls for it (drama, poetry, context, word meaning) | Planted only when the assignment's targets or items name the code |
| `depth` | The type and its instructions set the expected depth | none |
| `mastery` | When the course is above the standard's grade, check mastery | The writer is told to make the fault clear |
| `final_draft` | Judged on essays only, assuming the writing process | Essay only (already implied by its columns) |
| `course_grade` | Judged at the course grade only (9-10.RL.3.D) | Never planted |

**The conversion:**
- **Who and how:** a one-time lab command, `build-visibility`, reads the reviewed worksheet and writes the columns.
- **Afterwards:** the CSV is the record and Justin edits it directly. The worksheet stays as history.
- **Corrections it applies, which Justin already decided:**
  - 4.L.1.A.i is planted and visible in all four types. Its status is now `x`, but its type columns are blank
    because it was first marked `drop`;
  - grades 6-8 RL.3.D are dropped;
  - 9-10.RL.3.D is tagged `course_grade`.
- **Rows outside the worksheet:** the 39 codes the worksheet doesn't list are already `reviewable=false`. They get
  `plant=false` and all types false.

### The reader (production)

- **Where:** `agentic/src/agentic/standards/visibility.py`, in production. The review will need it, and production
  never imports the lab.
- **`load_visibility(path) -> dict[str, Visibility]`.**
  - `Visibility` holds `reviewable`, `plant`, `types: frozenset[str]` and `rules: frozenset[str]`.
  - It raises on a bad flag or an unknown tag, naming the line and code, as `read_reviewability` does today.
- **`visible(code, submission_type) -> bool`:** an unknown code is not visible.
- **The lab's `read_reviewability`** is rebuilt on it, so its callers keep working.

### The planter and the key (lab)

- **`evidenced(assignment, module_strand, levels, vis)`** keeps its current module and item rules, then keeps a code
  only when all of these hold:
  - `plant` is true;
  - `visible(code, assignment.type)`;
  - if tagged `assignment`, the code is in the assignment's targets or items;
  - it isn't tagged `course_grade`.
- **`key_codes`** returns exactly `evidenced`.
  - `SINGLE_DRAFT_EXCLUDED` and the `AnyOf` slot fallback go away, since what's written and what's keyed are now the
    same set.
  - The scorer keeps reading `any_of`, which new keys leave empty, so old keys still score.
- **The writer's prompt** marks `mastery` codes "make this clear". That's a one-line addition to the fault list
  `generate_course` already builds.
- **The test that kept `SINGLE_DRAFT_EXCLUDED` equal to `exclude_by_type`** changes to check that the record and
  `exclude_by_type` agree for paragraphs and short answers. It's retired when the review reads the record.

### The curriculum check

- **What it is:** a lab test over `curricula/*/assignments`.
- **What it checks:** every target, item standard and multiple-choice distractor standard must be reviewable and
  visible in that assignment's type.
- **Tagged `assignment`:** a code counts as called for when it is targeted.
- **Failures:** each one names the file and code.

### Tests (summary)

- **The reader:** parses each flag and tag; rejects bad values.
- **`evidenced`:**
  - drops a non-plantable code, an invisible code and an uncalled-for `assignment` code;
  - keeps a visible one.
- **`key_codes == evidenced`** for every type.
- **The conversion** reproduces the worksheet's counts: 77 drops plus the 3 grade 6-8 RL.3.D drops; 2 `change`.
- **The curriculum check** passes on the edited curriculum and fails on a copy with a21's old RI.3.A question.

## Left to the builder

- Exact parsing of the tag phrases from the notes column. The four phrases are fixed strings in the worksheet.
- Whether `build-visibility` stays as a command or becomes a one-time script in `agentic_lab/local/`. **My call:** a
  command, so a later worksheet revision can be re-applied.

## Calls I made (for Justin to check)

- Option B, one file, over a separate visibility file.
- Blank `ok_<type>` cells mean "not visible".
- New keys no longer use `AnyOf` slots.
- The `assignment` tag is satisfied by an assignment's targets or items, not by its prompt text.
