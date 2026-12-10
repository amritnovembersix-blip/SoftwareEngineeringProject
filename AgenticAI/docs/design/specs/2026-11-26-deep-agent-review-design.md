# Deep agent review pipeline: design

**Status:** draft for Justin's review, 2026-11-26. The build waits for the data rework
(`docs/superpowers/plans/2026-11-25-data-rework.md`, steps 1-4), so it is measured on clean data from the start.

## Why

The `supervised` pipeline splits the review into silos: each grade and strand reviewer judges alone, and the merge,
critic and arbiter steps reconcile the results afterwards. That causes the problems we keep measuring:

- **Misses.** A reviewer that sees one grade at a time misses problems that only show across grades.
- **Cross-grade duplicates.** Grade 3, 4 and 5 reviewers each flag their own version of one problem, and the
  arbiter has to collapse them afterwards.
- **Weak progression reasoning.** "How far up this skill does the student get?" is answered by stitching
  separate verdicts together, not by one judge looking at the whole progression.

The deep agent puts one coordinator in charge of each written submission. It sends groups of standards to cheap
reviewer subagents, sees every result as it arrives, shares what it learns between groups, and checks and settles
findings before the review is written.

## Goals

- **Better results than `supervised`:** higher recall, fewer cross-grade duplicate flags, and verdicts that read as
  a progression. All three are measured with the same evaluation harness and answer key.
- **No change outside the pipeline.** The same `ReviewResult` and the same Postgres rows, so the team's backend and
  frontend, the API contract and the evaluation harness all work unchanged.
- **Switchable.** `REVIEW_PIPELINE=deep` selects it. `supervised` stays, so the two can be compared run for run.
- **Different models per role,** to keep cost down: a stronger coordinator, cheap subagents.
- **Known cost and consistency.** Cost per submission and run-to-run agreement are reported like today's.

## Non-goals

- Multiple choice. It stays on today's lookup, with no model.
- Changing the database schema, the agentic API or the mock LMS contract.
- Deciding the subagent grouping now (see Grouping).
- Math or other subjects.

## Anti-goals (a failure even if it works)

- **Saved student text.** No student words in Postgres, logs, the trace or reasons. The coordinator's free-form
  thinking is never saved.
- **An agent too erratic to trust.** Week 1 agreement well below today's 96-97%.
- **A cost over the bar:** more than **$0.05 per student written assignment** on average (decided, Justin,
  2026-11-26; adjustable). For comparison, `supervised` costs about $0.018 on Haiku and about $0.10 on Gemini.
- **Output the backend can't read.**

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **A.** The `deepagents` package for everything: the coordinator and the subagents are full agents | Least building, but every subagent roams freely, so cost and variation rise everywhere, and today's reviewers and prompts are mostly rewritten | Not chosen |
| **B.** Our own agent loop in LangGraph: a coordinator node picks its next step from a fixed menu through `ChatModel` | Full reuse and tight caps, but a weaker agent: it can only take steps we pre-define | Not chosen |
| **C.** A hybrid: a `deepagents` coordinator, with our reviewers as subagents called as tools | Freedom where judgment is needed (what to check next, re-asking, settling duplicates); the repetitive reviewing stays fixed and cheap. Costs a second model path (a LangChain Adapter) | **Chosen (Justin, 2026-11-26)**: matches his design of a deep agent that uses subagents as tools |

## The shape

```
fetch ─► route ─┬─► mc lookup (unchanged) ───────────────────────────────────────► END
                └─► segment ─► scope ─► coordinator (deep agent) ─► assemble ─► root_cause ─► verify ─► END
                                          │  tools: review_group (subagent), ledger, check_reason,
                                          │         check_finding (Jev), finish
```

- **Entry and routing (the top-level supervisor) are kept.**
  - `fetch` and `route` are today's nodes: they fetch the submission and send multiple choice to the lookup.
  - `segment` is today's segmenter.
  - `scope` builds the in-scope standards for the course grade, minus the standards that the step 1 record says
    this assignment type can't show. Those excluded standards are recorded `not_evident` by `scope`, as
    `exclude_by_type` does today.
- **The coordinator** is one deep agent run per written submission. It replaces `supervised`'s planner, critic and
  arbiter.
- **`assemble`** turns the coordinator's final ledger into verdicts, observations and findings with today's
  `aggregate`.
- **`root_cause` and `verify` are today's nodes, unchanged.**
  - `root_cause` adds lower-grade root links.
  - `verify` (Jev) puts a confidence on every finding, which the professor asked for.

## The coordinator

- **What it is:** a `deepagents` agent, built with the package's agent constructor, on a LangChain chat model.
- **What it starts with:**
  - its prompt;
  - the assignment (context only, as today);
  - the numbered segments;
  - the groups in scope, each with its standards' codes and text.
- **What it decides:**
  - which groups to review, and in what order;
  - what context to pass along;
  - when to re-ask a group;
  - how to settle duplicates and conflicts;
  - when to check a finding with Jev;
  - when it is done.
- **Tools** (functions over the workspace; none persists anything):

| Tool | What it does |
|---|---|
| `review_group(group_id, context)` | Runs the subagent for one group and writes its verdicts to the ledger as `proposed`. Returns a summary: code, verdict, support level, segment ids and reason. `context` is the coordinator's note to the subagent, for example "grade 4 run-ons already found in S3". It passes the quote check and is capped in length |
| `ledger(filter)` | Reads the ledger: by group, by code, by status, or everything |
| `settle(code, action, reason)` | Changes one entry. `confirm` keeps it. `withdraw` changes the verdict to `meets` or `not_evident`, with a reason. `duplicate_of=<code>` folds it into another finding. Every change is kept in the entry's history |
| `check_reason(text)` | Counts the words and shortens the text to the profile's `reason_words`. It also rejects any reason that quotes the student (a word-sequence overlap with the segments). The ledger accepts only reasons that pass |
| `check_finding(code)` | Asks Jev about one finding and returns its probability. This is advice only: the coordinator decides what to do with a low score, such as re-asking the group, withdrawing the finding, or keeping it |
| `finish(summary)` | Ends the run. It is refused until every group has been reviewed at least once (Claude's call, see below). Only a cap can end a run with groups unreviewed; those are recorded `not_evident`, reviewer `deep:unreviewed` |

**Every group is reviewed at least once (Claude's call).** The coordinator chooses the order, the context and the
re-asks, but not whether a group is reviewed. A coordinator that skipped groups would lose recall, the first goal, and
would vary more between runs. This is the planner problem we just fixed.

- **Caps, from the profile:**
  - the most tool calls per submission;
  - the most `review_group` calls (counting re-asks);
  - the most Jev checks.
  
  At a cap, the run finishes with the ledger as it stands, and the trace marks it `capped`.
- **A budget per review:** `max_usd_per_review = 0.05` in the profile, adjustable like any setting.
  - Spend is priced from `agentic/config/pricing.toml` (`load_pricing`), and counts every role in the review:
    coordinator, subagents, Jev checks.
  - The coordinator sees its remaining budget. The first pass over every group comes first. Re-asks and Jev checks
    are optional, so they are the work that stops when the budget runs out.
  - At the budget, the run finishes with the ledger as it stands, and the trace marks it `over_budget`.
  - A model missing from `pricing.toml` can't be budgeted, so the review runs with the step caps only and the trace
    says so.
- **Cost for a whole run:** `--max-usd` keeps working, and the coordinator's tokens count toward it.

## Subagents

- **A subagent is one fixed, structured call through our existing `ChatModel`, not an agent.** Each call takes one
  group's standards, the segments and the coordinator's context note. It returns one verdict per standard, in
  today's verdict shape: verdict, support level, working grade, segments, reasons, and strength.
- **The prompt is new:** `group.v1`, built from today's `per_standard` and `progression` prompts. A group can span
  grades 3 to the course grade, so the prompt asks for a progression: which grade steps the student meets, and where
  the work falls short.
- **The checks stay as today:** the reviewer's output rules (`no_valid_evidence`, `reason_too_long`, and the rest)
  run on every reply. A broken reply is retried once, then dropped with its reason, as today.

## The workspace (the "schema")

It lives in memory, in the graph's state, for one review. It is never saved as such.

| Part | What it holds |
|---|---|
| `segments` | The numbered student text. Read-only, never saved |
| `groups` | Group id, name, and the standards in scope (code, grade, text) |
| `ledger` | One entry per judged standard. Each entry has `code`, `verdict`, `support_level`, `working_grade`, `segments`, `reasons`, `strength`, `proposed_by` (group and attempt), `status` (proposed, confirmed, withdrawn or duplicate), `jev` (probability, when checked) and `history` (each change, with the actor and a reason) |
| `notes` | The coordinator's context notes to subagents, after the quote check |
| `actions` | The coordinator's tool calls, in order: tool name, ids and codes. No free text beyond checked reasons and notes |

**What is saved:** the trace, through today's `ReviewResult.trace`. It holds `actions`, `notes`, the ledger without
segments, and the stages. None of it contains student text, and the quote check enforces that for every reason and
note. Postgres gets today's rows only.

## Grouping (open until the data rework is done)

The groups come from one table, chosen by a profile setting, so they can be compared without code changes.
Candidates:
- **Skill line:** `skill_families.json`, which the answer key already uses.
- **Concept Description:** the standards spreadsheet's concept column.
- **Theme/Big Idea Description:** the spreadsheet's big idea column.

Justin decides after steps 1-4. Until then, the build uses skill lines, because they exist today.

## Models per role

- The coordinator and the subagents each have a `model` and a reasoning level in the profile, as reviewers already
  do (`build_v2_chats`). Blank means `LLM_MODEL`.
- The starting point is a stronger coordinator (for example Sonnet 5.5) and cheap subagents (for example Haiku 5.5).
  Both are on the one configured provider; no vendor or model is hard-coded.

## The LangChain Adapter

- **What it is:** a new Adapter that builds a LangChain chat model with tool calling from `Settings` (provider,
  model, key, reasoning level, timeout). The coordinator uses it. Everything else keeps using `ChatModel`.
- **Rate limits** are shared with the `ChatModel` for the same provider and model.
- **`FAKE_LLM`** gets a scripted fake coordinator, so tests run with no keys.
- **New dependencies:** the `deepagents` package and the LangChain provider packages, pinned in `agentic/`. This
  changes the exported `AgenticAI/` folder, so it needs a note to the team when exported.

## Configuration

- A new `deep` profile in `bands.toml` holds:
  - the coordinator's prompt, model, reasoning and caps;
  - the subagents' prompt, model and reasoning;
  - the grouping table;
  - `reason_words = 15` (decided, Justin, 2026-11-26). This is the existing setting from PR #28: at most 20, the
    database's ceiling. `check_reason` and the subagents' output checks both read it. `supervised` stays at 12, so
    a comparison between the two pipelines should note the difference.
- Its settings enter the tuning hash, as other profiles' do.
- The prompts are versioned files under `agentic/prompts/` (`coordinator.v1`, `group.v1`).

## Output mapping (how the inputs and outputs stay the same)

- **Verdicts:** every in-scope standard gets one verdict.
  - Confirmed and proposed entries become verdicts. An entry still `proposed` at the end is kept as proposed: the
    coordinator never reviewed it.
  - `reviewer` is `deep:<group id>`, so evaluation can report results by group.
  - Withdrawn entries become `meets` or `not_evident`. Duplicates become `not_evident`, with the link to the kept
    finding recorded in the trace.
- **Observations, findings and strengths** are built by today's `aggregate`.
- **Links** come from `root_cause`, and **confidence** from `verify`.
- **`usage`, `models` and `prompt_versions`** have one entry per role (`coordinator`, `deep:<group>`, `root_cause`,
  `verify`).
- **`trace["stages"]`:**
  - `subagents` holds the growth areas as first proposed;
  - `coordinator` holds them after settling.

  So `evaluate --profile deep` prints a by-stage table, as `supervised` does.

## Measurement

The same `evaluate --course` harness and answer key, on the clean data from the rework, compares `deep` against
`supervised`:
- two runs by stage;
- a week 1 agreement run (`--repeat 2`);
- cost per student written assignment, against the $0.05 bar, and tool calls per review.

## What's reused

| Reused | From |
|---|---|
| `fetch`, `route`, the multiple-choice lookup, `segment` | the v2 graph |
| Scope exclusions | `exclude_by_type`, fed by the step 1 record |
| Reviewer output checks and the retry | `bands.py` |
| `aggregate`, `root_cause`, `verify` (Jev), the decision model Adapter | the v2 graph, `review/verify.py`, `decisions/jev.py` |
| Per-role models and reasoning | `build_v2_chats`, `chat_key` |
| The trace, stages, by-stage evaluation, `--max-usd`, `--repeat` | the v2 graph, `eval_v2.py` |

## Left to the builder

- The exact `deepagents` version, and how its built-in tools (to-do list, files) are kept or switched off. The
  workspace tools above replace its files.
- The quote-check threshold (word-sequence length).
- Cap defaults (a starting point; tuned after the first run).
- Where the code lives: `agentic/src/agentic/review/deep/`. Production never imports the lab.
- Updating `docs/sass_agentic_class_diagram.puml` with the deep review subgraph, in the same change, called out.

## Open questions for Justin

None. The reason length (15) and the cost bar ($0.05 per student written assignment) are decided.
