# Assignment-Scoped Review: Design (addendum to the MVP spec)

- **Status:** DRAFT
- **Author:** Justin Keck
- **Date:** 2026-10-05
- **Amends:** `docs/superpowers/specs/2026-10-01-agentic-mvp-design.md` (§3, §5, §10, §11)

## 1. Problem

The full-list review forces a yes/no verdict on every in-scope standard, so a single essay is judged against standards its assignment never called for. Real examples from `classroom_1.01`, for a student labeled "meets all standards":

- **RL.1.D:** "focuses on only one theme instead of two or more"
- **RL.2.B:** "no analysis of how point of view impacts the story"

A teacher's assignment targets a mix of standards, and often only part of one (one theme, not two).

## 2. Decisions

1. **Third verdict.** Each targeted standard is judged as one of:
   - `not_evident`: not called for by the assignment, or no evidence in the essay
   - `meets`
   - `weakness`, with a severity and paragraph evidence

   Only `weakness` becomes a finding.
2. **Assignments declare targeted standards.** They are the outer boundary of the review, and the only codes labels may use.
3. **The reviewer sees the assignment's title and prompt as context only.** It uses them to decide which standards, and which parts of each, were called for. It judges quality only against the standard's wording, and never reports "did not follow instructions".
   - This reverses the MVP decision "assignment description not used", in a controlled and measurable way.
   - The context is switched by `ASSIGNMENT_CONTEXT` (default `on`) and `--assignment-context on|off`.
4. **The evaluation measures it.** `evaluate --compare-context` runs the same reviews with context on and off.

## 3. Assignment file (`data/synthetic/classroom_<v>.assignment.json`)

| Field | Type | Meaning |
|---|---|---|
| `id` | str | Short slug, e.g. `rl-theme` |
| `type` | `argument` / `rl` / `ri` | As before |
| `text` | str or null | The text the essay is about |
| `title` | str or null | The assignment title (Canvas `name`) |
| `prompt` | str or null | The teacher's wording (Canvas `description`) |
| `targets` | list[str] | Targeted standard codes. Empty means the strands decide the scope (current behavior) |
| `strands` | list[str] | As before. Ignored for scope when `targets` is non-empty |

- A missing file means `argument`, W only, no targets: `classroom_1.00` is unchanged.
- **Starter library,** committed:

| Classroom | id | Assignment | Targets |
|---|---|---|---|
| 1.01 | `rl-theme` | Theme in *Animal Farm* | RL.1.A, RL.1.D, RL.2.D, W.2.A, W.3.A.a–d |
| 1.02 | `rl-pov` | Narration and order of events | RL.1.A, RL.2.A, RL.2.B, W.2.A, W.3.A.a–d |
| 1.03 | `rl-language` | Squealer's propaganda language | RL.1.A, RL.1.B, RL.2.C, W.3.A.b, W.3.A.c |
| 1.04 | `ri-preface` | Orwell's preface: purpose and context | RI.1.A, RI.1.D, RI.2.B, RI.3.C, W.2.A, W.3.A.a–d |

All codes are prefixed with `9-10.`.

## 4. Review changes

### 4.1 Scope

- **`TargetFilter` (a Decorator):** keeps only the target codes. It stacks with `StrandFilter`.
- **`wiring.build_review_standards`** applies `TargetFilter` when the assignment has targets, and otherwise `StrandFilter` (unchanged).
- **The demo's RL/RI checkboxes apply only when the assignment has no targets.** With targets, the scope is fixed by the assignment.

### 4.2 Assignment context through the LMS Target

- **New method:** `LMSClient.get_assignment(course_id, assignment_id) -> Assignment(id, name, description)`. These are the Canvas field names from `contracts/mock-lms-api.yaml`.
- **`FileLMSClient`** reads `title` → `name` and `prompt` → `description` from the assignment file.
- **The `fetch` node** stores the `assignment_context` (name + description) in state when `ASSIGNMENT_CONTEXT=on`, and `None` otherwise.

### 4.3 Verdicts (FullListStrategy)

- **Output schema:** `StandardAssessment {standard_code, verdict: meets|weakness|not_evident, severity: approaching|developing|beginning|null, evidence: [{paragraph, reason}]}`.
- **Guards** (additions to the existing ones):
  - A `weakness` with no valid evidence, or no valid severity, is dropped (`no_valid_evidence:<code>` / `bad_severity:<code>`).
  - `meets` and `not_evident` ignore any evidence.
- **Result:**
  - `Observation` gains `severity`.
  - `Finding.severity` is the most severe of its observations (beginning > developing > approaching).
  - A new `ReviewResult.not_evident: list[str]` lists the codes.
  - `met_standards` holds only the `meets` codes.

### 4.4 Prompts

- **With context on:** the assess, analyze and judge prompts add an `Assignment (context only)` block, plus this rule in the system prompt:

  > Use the assignment only to decide which standards, and which parts of each standard, the assignment called for. Judge quality only against the standard's own wording. Never report a weakness for not following the assignment's instructions. If a standard (or part of it) was not called for, or the essay gives no evidence for it, answer not_evident.

- **With context off:** the same `not_evident` instruction, without the assignment block.

### 4.5 RAG

- RAG gets the same scope and the same context block.
- The judge's `null` stays "not a weakness".
- RAG returns no `not_evident` list (it is empty).

### 4.6 Jev

- The state gains `assignment` (name + description) when the context is on.
- The finding check is unchanged.
- The missed-weakness check runs on `meets` standards only.

## 5. Generator and labels

- **Essay prompt:** `build_prompt` uses the assignment's `prompt` when present, and otherwise the type template.
- **Target check:** `generate-essays` rejects a labels file containing an underdeveloped code that isn't in `targets`, with the error `labels use codes outside the assignment targets: <codes>`, exit 2. Codes are not essay text.

## 6. Evaluation

- **Scope:** the allowed codes come from the same scope filter as the review, i.e. the targets when present.
- **`--compare-context`:** for each requested strategy, runs `<strategy>` (context on) and `<strategy>-noctx` (context off) side by side.
- **New report items for each run:**
  - `not_evident` counts per code
  - recall by labeled level (Approaching / Developing / Beginning)

## 7. Demo

- A collapsible **Assignment** panel shows the title and prompt.
- Findings show a **severity** badge.
- A **Not evident** list.
- A **"Use assignment context"** checkbox.
- The **RL/RI checkboxes** show only for assignments without targets.

## 8. Testing

All test-first:
- `TargetFilter` on its own, and stacked with `StrandFilter`.
- Assignment file round-trip, including targets, title and prompt.
- `get_assignment` on the file LMS client.
- Verdict guards and severity aggregation.
- Prompt text with context on and off, including that the rule text is present.
- Jev request with the assignment, and the missed-weakness check limited to `meets`.
- The generator's target check.
- The evaluation's context comparison, `not_evident` counts and recall by level.
- The demo in fake mode.

## 9. Out of scope

- Persisting severity or `not_evident` to Postgres.
- Multiple assignments per classroom.
- Regenerating the 1.01–1.04 label files. Justin does that with the provided prompts.
