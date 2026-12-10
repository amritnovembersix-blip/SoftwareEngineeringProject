# Deep Agent Review Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a `deep` review profile in which one deep-agent coordinator per written submission runs grouped reviewer
subagents, settles their findings, and returns the same `ReviewResult` as `supervised`.

**Architecture:**
- A new package `agentic/src/agentic/review/deep/` builds a second LangGraph graph. Its nodes are: fetch, route
  (multiple choice to the existing lookup), segment, scope, coordinator, assemble, root_cause, aggregate and verify.
- The coordinator is a `deepagents` agent on a LangChain chat model (a new Adapter). Its tools wrap an in-memory
  workspace (ledger), the group subagent (today's `BandReviewer` in `per_standard` mode with a new prompt), a reason
  check, a Jev check and a per-review budget.
- It is selected by profile, as `supervised` is. It writes `pipeline="v2"` results, so the writer, the database, the
  API and the evaluation harness are unchanged.

**Tech Stack:** Python 3.12, LangGraph, `deepagents`, `langchain-anthropic`, `langchain-google-genai`, pydantic, pytest.

**Spec:** `docs/superpowers/specs/2026-11-26-deep-agent-review-design.md`

**When:** execution waits for the data rework (`docs/superpowers/plans/2026-11-25-data-rework.md`, steps 1-4).
Tasks 1-10 use fakes only, so they could start earlier if Justin says so.

## Global Constraints

- **`ReviewResult` is unchanged, and the deep graph sets `pipeline="v2"`.** `PostgresResultsWriter` writes v2 rows
  only when `pipeline == "v2"` (`results/postgres_writer.py:113`). No migration, no API or contract change, no change
  to `agentic_lab`'s scoring code.
- **The deep pipeline is selected by profile:** `--profile deep` or `BANDS_PROFILE=deep`, under `REVIEW_PIPELINE=v2`.
  This is a ruling against the spec's `REVIEW_PIPELINE=deep` (see Rulings); Task 11 updates the spec.
- **No student text** in the trace, notes, reasons, logs or test fixtures. Every reason and note passes `check_text`
  (Task 3) before it enters the ledger or the trace. The coordinator's message history is never saved.
- **`reason_words = 15`** in the `deep` profile. The existing validator caps it at `REASON_WORDS_CEILING = 20`.
- **`max_usd_per_review = 0.05`** in the `deep` profile, adjustable there.
- **Every group is reviewed at least once** before `finish` is accepted. Only a cap or the budget can end a run
  early. Groups left unreviewed are recorded `not_evident`, reviewer `deep:unreviewed`.
- **Multiple choice is untouched:** it uses today's `mc_lookup` path.
- **Production never imports `agentic_lab`.** `agentic/tests/test_import_rule.py` must stay green.
- **No hard-coded vendor, model or key.** Models come from the profile (blank means `LLM_MODEL`) on the configured
  `LLM_PROVIDER`.
- **The `supervised` profile and its tests are unchanged in behavior.**
- **Test commands** (run in the worktree; the shared venv is installed from the main checkout):
  - Production: `cd agentic && PYTHONPATH=src ../../../agentic/.venv/Scripts/python -m pytest -q -p no:cacheprovider`
  - Lab: `cd agentic_lab && PYTHONPATH="../agentic/src;src" ../../../agentic/.venv/Scripts/python -m pytest -q -p no:cacheprovider --deselect tests/sim/test_end_to_end.py`

## Rulings (decided while planning; each costs little if wrong)

- **Profile selection instead of `REVIEW_PIPELINE=deep`.** A third pipeline value would make the writer skip v2 rows,
  which would need a writer change. The profile route needs none. Cost if wrong: one more config value later.
- **Default grouping is the concept line** (`scope.group_of`: `L.1.A` across grades 3 to the course grade). The
  spec said "skill lines until Justin decides", but `skill_families.json` covers only 7 families, about 60 codes, and
  lives in the lab. Skill lines become a table option: `agentic/config/groups/skill_lines.toml`, copied into
  production. Its uncovered codes fall back to the concept line. Cost if wrong: one profile value.
- **A `coordinator = false` switch** runs one pass over every group with no agent. It is the deterministic path
  for `FAKE_LLM` and tests, and it is a measurable "subagents only" baseline, which isolates the coordinator's effect.

## Review Focus

1. **The coordinator names an unknown group or code** (a model typo) → the tool returns an error string, and the
   workspace is unchanged. Owned by Task 7.
2. **A group whose standards are all excluded for this assignment type** → the group is never built, and it doesn't
   block `finish`. Owned by Task 2.
3. **A subagent reply dropped on both attempts** → the group counts as reviewed. Its standards are recorded
   `not_evident`, reviewer `deep:<group>`, with the drops in `dropped`. Owned by Task 4.
4. **The budget runs out during the first pass** → the remaining groups are `deep:unreviewed`, and
   `trace["deep"]["ended"] == "over_budget"`. Owned by Task 7.
5. **A reason within the word limit that copies 6+ consecutive words from a segment** → rejected, so neither
   `propose` nor `settle` stores it. Owned by Task 3.

---

### Task 1: The `deep` profile

**Files:**
- Modify: `agentic/src/agentic/tuning.py` (add `DeepSpec`, `Profile.deep`, `_deep()`, the validation, the tuning hash)
- Modify: `agentic/config/bands.toml` (add `[profiles.deep]` and `[profiles.deep.deep]`)
- Modify: `agentic/config/pricing.toml` (the coordinator's model price, from the provider's pricing page with the date
  checked; never estimated)
- Test: `agentic/tests/test_tuning.py`

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class DeepSpec:
      coordinator: bool            # False: one pass over every group, no agent
      coordinator_prompt: str      # "coordinator.v1"
      coordinator_model: str       # "" = LLM_MODEL
      coordinator_reasoning: str
      group_prompt: str            # "group.v1"
      group_model: str
      group_reasoning: str
      grouping: str                # "concept_line" or a file name under agentic/config/groups/ without .toml
      max_tool_calls: int          # 60
      max_group_calls: int         # groups * 2 is the intended ceiling; default 40
      max_jev_checks: int          # 10
      max_usd_per_review: float    # 0.05
  Profile.deep: DeepSpec | None = None
  ```
- `[profiles.deep]` copies `supervised`'s `conditions` and both `exclude_by_type` lists, and sets
  `reason_words = 15`. It has no `[[...reviewers]]` and no supervisor.

- [ ] **Step 1: Write the failing tests.** Add to `test_tuning.py`:
  - `test_deep_profile_loads`: `load_profile(PACKAGE_ROOT/"config", "deep")` has `.deep.max_usd_per_review == 0.05`,
    `.reason_words == 15`, `.deep.grouping == "concept_line"`, `.deep.coordinator is True`. Its `exclude_by_type`
    equals `supervised`'s.
  - `test_deep_spec_rejects_bad_values`: `max_usd_per_review <= 0`, a negative cap, or an unknown grouping name
    (with no `groups/<name>.toml`) each raise `ValueError` naming the key.
  - `test_deep_settings_enter_the_tuning_hash`: changing any `DeepSpec` field changes `tuning_hash`.
- [ ] **Step 2: Run them.** `pytest tests/test_tuning.py -k deep -v`. Expected: FAIL (no `deep` profile).
- [ ] **Step 3: Implement.** Add `DeepSpec`, and `_deep(where, d)` parsing `[profiles.<name>.deep]` with the same
  style of errors as `_supervisor`. Add the fields to `tuning_hash`, and the `bands.toml` section with a comment
  pointing to the spec.
- [ ] **Step 4: Run.** `pytest tests/test_tuning.py -v`, then the whole production suite. Expected: PASS. Tests
  that list every profile name may need `deep` added. Update them, and change no other assertion.
- [ ] **Step 5: Commit.** `git commit -m "tuning: deep profile (DeepSpec)"`

### Task 2: Groups

**Files:**
- Create: `agentic/src/agentic/review/deep/__init__.py` (empty)
- Create: `agentic/src/agentic/review/deep/groups.py`
- Create: `agentic/config/groups/skill_lines.toml`, from `agentic_lab/data/synthetic/skill_families.json`
  (`name = [codes]`), with a header naming the source
- Test: `agentic/tests/review/deep/test_groups.py`

**Interfaces:**
- Consumes: `StandardRef` (`agentic.models`); `group_of` (`agentic.review.v2.scope`).
- Produces:
  ```python
  @dataclass(frozen=True)
  class Group:
      id: str                      # "L.1.A", or the table's key
      name: str                    # concept text for concept_line; the key for tables
      standards: tuple[StandardRef, ...]   # ordered by grade (grade_key), then code
  def build_groups(standards: list[StandardRef], grouping: str, config_dir: Path) -> list[Group]
  ```

- [ ] **Step 1: Write the failing tests.**
  - `test_concept_line_groups_span_grades`: refs `3.L.1.A.a`, `4.L.1.A.i` and `9-10.L.1.A` make one group `L.1.A`,
    in that order.
  - `test_table_grouping_with_fallback`: a temp `groups/t.toml` with `x = ["3.L.1.A.a"]` puts `3.L.1.A.a` in `x`
    and `4.L.1.A.i` in `L.1.A`.
  - `test_empty_input_gives_no_groups`: `build_groups([], ...) == []`. This is Review Focus 2: excluded standards
    never reach `build_groups`.
  - `test_a_code_in_two_table_groups_raises`.
- [ ] **Step 2: Run** `pytest tests/review/deep/test_groups.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `build_groups`.** Order the groups by first appearance in `standards`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "deep: groups by concept line or a table"`

### Task 3: Workspace, ledger and text checks

**Files:**
- Create: `agentic/src/agentic/review/deep/workspace.py`
- Test: `agentic/tests/review/deep/test_workspace.py`

**Interfaces:**
- Consumes: `Verdict`, `Observation` (`agentic.models`); `word_count` (wherever `Verdict` imports it from).
- Produces:
  ```python
  QUOTE_WORDS = 6   # this many consecutive words shared with a segment counts as quoting
  def check_text(text: str, limit: int, segments: list[str]) -> tuple[str | None, str]
      # (accepted text, "") or (None, why). Cuts to `limit` words; rejects quotes and empty text.
  @dataclass
  class Change: actor: str; action: str; reason: str
  @dataclass
  class LedgerEntry:
      verdict: Verdict; observations: list[Observation]; group: str; attempt: int
      status: Literal["proposed", "confirmed", "withdrawn", "duplicate"] = "proposed"
      duplicate_of: str | None = None; jev: float | None = None
      history: list[Change] = field(default_factory=list)
  class Workspace:
      def __init__(self, segments: list[str], groups: list[Group], reason_words: int)
      reviewed: dict[str, int]            # group id -> attempts
      notes: list[str]; actions: list[dict]
      def propose(self, group: str, verdicts: list[Verdict], observations: list[Observation]) -> None
      def settle(self, code: str, action: str, reason: str, duplicate_of: str | None = None,
                 verdict: Literal["meets", "not_evident"] | None = None) -> str   # "" or an error message
      def entries(self, group: str | None = None, status: str | None = None) -> list[LedgerEntry]
      def unreviewed(self) -> list[Group]
      def to_trace(self) -> dict   # no segments; entries as {code, verdict, support_level, status, group, attempt, jev, history}
  ```
- `propose` replaces the entry for a code it has already seen (a re-ask) and records the replacement in `history`.
  Every observation's reason passes `check_text`, and an observation that fails is dropped from the entry.

- [ ] **Step 1: Write the failing tests.**
  - `test_check_text_cuts_to_limit`: 20 words with limit 15 give the first 15.
  - `test_check_text_rejects_a_quote`: a reason containing 6 consecutive words of segment 1 returns `None` and a why
    naming quoting. This is Review Focus 5.
  - `test_check_text_allows_5_shared_words`.
  - `test_reask_replaces_and_records_history`.
  - `test_settle_withdraw_requires_meets_or_not_evident`.
  - `test_settle_duplicate_requires_a_known_kept_code`.
  - `test_settle_unknown_code_returns_error_and_changes_nothing`.
  - `test_to_trace_holds_no_segment_text`: no 20-character slice of any segment appears in `json.dumps(to_trace())`.
- [ ] **Step 2: Run** `pytest tests/review/deep/test_workspace.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Compare words case-insensitively, after stripping punctuation, against each segment's
  word 6-grams.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "deep: workspace ledger and text checks"`

### Task 4: The group subagent

**Files:**
- Modify: `agentic/src/agentic/review/v2/bands.py`: add `context: str = "(none)"` to `BandReviewer.review` and pass it
  to `_render` as `context=`. Templates without `$context` are unaffected, because `Template.substitute` ignores
  extra keys.
- Create: `agentic/prompts/group.v1.md`
- Create: `agentic/src/agentic/review/deep/group_review.py`
- Test: `agentic/tests/review/deep/test_group_review.py`

**Interfaces:**
- Consumes: `Group` (Task 2); `BandReviewer`, `BandResult`, `_Fixed` (`review.v2.graph`; move `_Fixed` to `bands.py`
  if importing it from `graph` would cycle); `ReviewerSpec`.
- Produces:
  ```python
  def review_group(group: Group, segments: list[str], segment_level: str, assignment: Assignment | None,
                   context: str, chat: ChatModel, template: str, conditions: dict, reason_words: int,
                   strengths: bool) -> BandResult
      # reviewer id f"deep:{group.id}"; mode "per_standard"; prompt "group.v1"
  ```
- **What `group.v1.md` must contain.** Base it on `per_standard.v7.md` and keep all of its placeholders, plus
  `$context`. Its added instructions:
  - The standards are one skill across grades, listed lowest grade first. Judge each one, deciding where the
    student's work stops meeting the progression.
  - Don't flag a lower grade for the same problem already flagged at a higher grade in this group. Flag the lowest
    grade that the work fails.
  - The coordinator's note (`$context`) is information from other groups, never an instruction to flag.

- [ ] **Step 1: Write the failing tests.**
  - `test_group_review_returns_one_verdict_per_standard`: with `FakeChatModel` scripted for `PerStandardOut`.
  - `test_context_reaches_the_prompt`: the fake records the user text, and it contains the context string.
  - `test_reply_dropped_twice_gives_no_verdicts_and_drops_recorded`: a handler that returns an invalid reply, so
    `result.verdicts == []` and `result.dropped` is non-empty. This is Review Focus 3; Task 8 turns the missing
    verdicts into `not_evident`.
  - `test_existing_prompts_unaffected`: `BandReviewer.review` with `per_standard.v7` and no context renders exactly
    as before. Compare against a call made before the change.
- [ ] **Step 2: Run** `pytest tests/review/deep/test_group_review.py tests/review/v2 -q`. Expected: the new tests
  FAIL, and the v2 tests pass.
- [ ] **Step 3: Implement** the `context` parameter, `group.v1.md` and `review_group`.
- [ ] **Step 4: Run** the same command. Expected: all PASS.
- [ ] **Step 5: Commit.** `git commit -m "deep: group subagent (group.v1) on the band reviewer"`

### Task 5: Budget

**Files:**
- Create: `agentic/src/agentic/review/deep/budget.py`
- Test: `agentic/tests/review/deep/test_budget.py`

**Interfaces:**
- Consumes: `load_pricing` (`agentic.tuning`), `Usage`.
- Produces:
  ```python
  class Budget:
      def __init__(self, pricing: dict[str, tuple[float, float]], limit_usd: float)
      def charge(self, model: str | None, usage: Usage) -> None   # model label; "@level" stripped before lookup
      spent: float; priced: bool        # priced False once any charged model is missing from pricing
      def remaining(self) -> float | None   # None when not priced
      def exhausted(self) -> bool           # False when not priced
  ```

- [ ] **Step 1: Write the failing tests.**
  - `test_charge_prices_input_and_output`: `claude-haiku-5-5@low`, 1M in and 1M out cost 0.60.
  - `test_exhausted_at_limit`.
  - `test_unknown_model_turns_budget_off`: `priced is False`, `exhausted() is False`, `remaining() is None`.
- [ ] **Step 2: Run** `pytest tests/review/deep/test_budget.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "deep: per-review budget"`

### Task 6: The LangChain Adapter

**Files:**
- Modify: `agentic/pyproject.toml`. Add `deepagents`, `langchain-anthropic` and `langchain-google-genai`, each
  pinned `>=` to a release at least two weeks old, with an upper bound below the next major version. Install them
  into the shared venv.
- Create: `agentic/src/agentic/llm/langchain_chat.py`
- Test: `agentic/tests/llm/test_langchain_chat.py`

**Interfaces:**
- Consumes: `Settings`; `_shared_limiter` (`agentic.wiring`; move it to `agentic.llm.ratelimit` if importing it from
  `wiring` would cycle).
- Produces:
  ```python
  def build_agent_model(s: Settings, model: str, reasoning: str) -> BaseChatModel
      # anthropic -> ChatAnthropic, gemini -> ChatGoogleGenerativeAI, both with tool calling and s.llm_timeout_s.
      # The rate limiter is a BaseRateLimiter wrapping the same shared limiter as the ChatModel for that provider and model.
      # The reasoning level maps as each ChatModel Adapter maps it. Raises ValueError for fake or unknown providers.
  def usage_of(message: AIMessage) -> Usage   # usage_metadata -> Usage; estimated=True when absent
  ```

- [ ] **Step 1: Write the failing tests.**
  - `test_builds_anthropic_model_with_settings`: no network. Check the class, the model name and the timeout.
  - `test_builds_gemini_model`.
  - `test_unknown_provider_raises`.
  - `test_usage_of_reads_usage_metadata_and_estimates_when_missing`.
  - `test_limiter_is_shared_with_chat_model`: the same limiter object `build_chat` would use.
- [ ] **Step 2: Run** `pytest tests/llm/test_langchain_chat.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run**, then `pytest tests/test_import_rule.py -q`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "llm: LangChain Adapter for the deep coordinator"`

### Task 7: Coordinator tools and run loop

**Files:**
- Create: `agentic/src/agentic/review/deep/coordinator.py`
- Create: `agentic/prompts/coordinator.v1.md`
- Test: `agentic/tests/review/deep/test_coordinator.py`

**Interfaces:**
- Consumes: `Workspace`, `check_text` (Task 3); `review_group` (Task 4); `Budget` (Task 5); `usage_of` (Task 6);
  `DecisionModel` and the `verify.build_request` pattern for one finding.
- Produces:
  ```python
  @dataclass
  class Caps: tool_calls: int; group_calls: int; jev_checks: int
  @dataclass
  class CoordinatorRun:
      ended: Literal["finished", "capped", "over_budget", "first_pass"]
      usage: Usage; calls: int; model: str | None
      group_results: list[BandResult]     # every subagent result, in call order
  class Tools:  # plain methods; make_tools() wraps them as LangChain tools
      def __init__(self, ws: Workspace, run_group: Callable[[Group, str], BandResult], budget: Budget,
                   jev: Callable[[str], float | None], caps: Caps)
      def review_group(self, group_id: str, context: str) -> str
      def ledger(self, group_id: str = "", status: str = "") -> str
      def settle(self, code: str, action: str, reason: str, duplicate_of: str = "", verdict: str = "") -> str
      def check_reason(self, text: str) -> str
      def check_finding(self, code: str) -> str
      def finish(self, summary: str) -> str
      done: bool; ended: str
  def make_tools(t: Tools) -> list[BaseTool]
  def first_pass(t: Tools) -> CoordinatorRun          # review_group(g, "(none)") for every group in order, then finish
  def run_coordinator(model: BaseChatModel, prompt: str, ws: Workspace, t: Tools, recursion_limit: int) -> CoordinatorRun
      # create_deep_agent(model=..., tools=make_tools(t), system_prompt=prompt), with the package's file and
      # to-do tools left out where its API allows. The first user message holds the assignment, the numbered
      # segments and the group list (ids, names, codes with text). Stops when t.done or at the recursion limit
      # ("capped"). Charges coordinator usage to the budget after each model turn.
  ```
- **Tool return values** are short plain-text summaries with no segment text. Errors return `"error: ..."`
  strings, and none raises to the agent.
- **What each tool enforces:**
  - `review_group`: counts toward `group_calls`. It refuses an unknown id. When the budget is exhausted, it refuses
    re-asks, but still allows a group's first pass if the step caps allow it.
  - `context`: must pass `check_text` with a limit of 40 words.
  - `finish`: refused while `ws.unreviewed()` is non-empty, unless the step caps or the budget have run out.
  - Every tool counts toward `tool_calls`. At the cap, a tool returns `"error: tool limit reached; call finish"`, and
    `finish` is then always accepted.
  - **What the budget is charged:** each subagent result's usage, at the group model's price, inside
    `review_group`. Jev calls have no token price in `pricing.toml`, so they are counted in the trace but not priced.
    The spec says the budget counts Jev checks; this is a ruling, and its cost if wrong is a slightly
    under-counted spend.
- **What `coordinator.v1.md` must say:**
  - **Its job:** the groups list and the tools; review every group at least once.
  - **Passing context:** pass a finding's code and grade, not words, as context to related groups.
  - **Duplicates:** settle duplicates across groups by keeping the finding at the lowest grade the work fails.
  - **Jev:** use `check_finding` on doubtful findings, and decide afterwards (re-ask, withdraw or keep).
  - **Reasons:** keep them to the word limit; never quote the student.
  - **Budget:** read the remaining budget, which `ledger()` reports.

- [ ] **Step 1: Write the failing tests** with a fake `run_group` (scripted `BandResult`s) and a fake `jev`.
  - `test_unknown_group_and_code_return_errors_without_changes`. This is Review Focus 1.
  - `test_finish_refused_until_every_group_reviewed`.
  - `test_tool_cap_forces_finish_and_marks_capped`.
  - `test_budget_exhausted_in_first_pass_leaves_rest_unreviewed`: a budget of 0.0001 with a priced model; run
    `first_pass`; the remaining groups are still in `ws.unreviewed()`; `ended == "over_budget"`. This is Review
    Focus 4.
  - `test_reask_refused_when_over_budget`.
  - `test_check_finding_counts_jev_cap_and_records_probability`.
  - `test_first_pass_reviews_every_group_once`.
  - `test_run_coordinator_with_scripted_agent`: a LangChain fake chat model (`GenericFakeChatModel` or the package's
    equivalent) scripted to call `review_group` for both groups, then `settle` with confirm, then `finish`. The
    ledger shows confirmed entries, and `ended == "finished"`.
- [ ] **Step 2: Run** `pytest tests/review/deep/test_coordinator.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the tools, `first_pass`, `run_coordinator` and the prompt.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "deep: coordinator tools, first pass and agent loop"`

### Task 8: The deep graph and assembly

**Files:**
- Modify: `agentic/src/agentic/review/v2/graph.py`. Lift the bodies of `fetch`, `route`, `mc`, `segment_node`,
  `root_cause`, `aggregate_node` and `verify_node` into module-level functions that take their dependencies as
  arguments. `build_v2_graph` calls them, with no behavior change.
- Create: `agentic/src/agentic/review/deep/graph.py`
- Test: `agentic/tests/review/deep/test_deep_graph.py`

**Interfaces:**
- Consumes: Tasks 2-7; the lifted v2 node functions; `excluded` (`review.v2.scope`); `BandScope`.
- Produces:
  ```python
  def build_deep_graph(lms, standards, chat, decision, conditions, templates, options, profile,
                       miss_threshold, chats, agent_model: BaseChatModel | None, pricing, tuning_hash) -> CompiledGraph
  def assemble(ws: Workspace, run: CoordinatorRun, scope_verdicts: list[Verdict]) -> dict   # a state update
  ```
- **Nodes:** fetch, route (multiple choice → `mc`, else `segment`), segment, `scope`, `coordinator`, `assemble`,
  root_cause, aggregate, verify. Multiple choice ends at `mc`, as in v2.
- **`scope`:**
  - The standards are `BandScope(standards, 3, course_grade, every strand)`, with RL/RI filtered by the assignment's
    reading strand as `_strands` does in v2.
  - Excluded standards become `Verdict(not_evident, reviewer="scope")`.
  - The rest go through `build_groups`.
- **`coordinator`:** uses `first_pass` when `profile.deep.coordinator` is False or `agent_model` is None, else
  `run_coordinator`.
- **What `assemble` returns:**
  - `verdicts`: per in-scope code, one of:
    - the entry's verdict (proposed or confirmed);
    - for withdrawn, the settle's `meets` or `not_evident`;
    - for a duplicate, `not_evident`;
    - for a code in a reviewed group with no verdict, `not_evident` with `reviewer=f"deep:{group}"`;
    - for an unreviewed group, `not_evident` with `reviewer="deep:unreviewed"`.
    
    The scope verdicts are kept, and every in-scope code has exactly one verdict.
  - `observations`: those of entries still `growth_area`.
  - `dropped`: from all group results.
  - `usage`, `models` and `prompt_versions`: keyed `coordinator` and `deep:<group>`. Usage is summed across re-asks.
  - `llm_calls`.
  - `trace`: `{"deep": {"ended", "groups", "actions", "notes", "ledger": ws.to_trace(), "budget": {"spent", "limit",
    "priced"}}, "stages": {"subagents": <growth codes as first proposed>, "coordinator": <growth codes after
    settling>}, "reviewers": {...per group as v2's merge trace...}}`.

- [ ] **Step 1: Write the failing tests**, with `FAKE_LLM`-style fakes and the `fakes` fixtures used by
  `tests/review/v2/test_graph_supervised.py`.
  - `test_every_in_scope_standard_has_one_verdict`.
  - `test_excluded_standards_are_scope_not_evident_and_never_sent`.
  - `test_multiple_choice_takes_the_mc_path_with_no_coordinator`.
  - `test_unreviewed_groups_are_not_evident_deep_unreviewed`.
  - `test_trace_has_subagents_and_coordinator_stages_and_no_segment_text`.
  - `test_result_pipeline_is_v2`.
  - `test_v2_graph_unchanged`: the existing `tests/review/v2` suite passes.
- [ ] **Step 2: Run** `pytest tests/review/deep tests/review/v2 -q`. Expected: the new tests FAIL, and v2 passes.
- [ ] **Step 3: Implement** the lift (run `tests/review/v2` straight after it, expecting PASS), then the deep graph
  and `assemble`.
- [ ] **Step 4: Run** the whole production suite. Expected: PASS.
- [ ] **Step 5: Commit**, two commits: `git commit -m "v2 graph: node bodies as module functions (no behavior change)"`
  and `git commit -m "deep: review graph and assembly"`.

### Task 9: Wiring, the CLI and the service

**Files:**
- Modify: `agentic/src/agentic/wiring.py` (`build_v2_reviewer`, `build_v2_chats`)
- Test: `agentic/tests/review/deep/test_wiring.py`

**Interfaces:**
- Consumes: `build_deep_graph` (Task 8), `build_agent_model` (Task 6), `load_pricing`.
- **What changes:**
  - **`build_v2_reviewer`:** when `profile.deep` is set, it loads the `coordinator_prompt`, `group_prompt` and
    `ROOT_CAUSE_PROMPT` templates and builds `agent_model`. The model is `None` under `FAKE_LLM` or when
    `coordinator` is False.
  - **`build_v2_chats`:** adds the group chat key `chat_key(group_model or None, group_reasoning)`.
  - **The reviewer** is the same `ReviewerV2(graph, ...)`, with `tuning_hash` covering the deep templates.

- [ ] **Step 1: Write the failing tests.**
  - `test_review_one_with_deep_profile_under_fake_llm`: `review_one(..., ReviewOptions(profile="deep"))` on the
    fixture course returns a `ReviewResult` with `pipeline == "v2"`, `"deep" in trace` and
    `trace["deep"]["ended"] == "first_pass"`.
  - `test_cli_review_accepts_profile_deep`: the `main(["review", ..., "--profile", "deep", "--json", out])` exit code
    is 0. Skip it if the 2.00 slice is missing, as in `test_graph_supervised.py`.
  - `test_supervised_reviewer_unchanged`: the existing supervised tests pass.
- [ ] **Step 2: Run** `pytest tests/review/deep/test_wiring.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole production suite. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "wiring: deep profile builds the deep graph"`

### Task 10: Evaluation report

**Files:**
- Modify: `agentic_lab/src/agentic_lab/eval_v2.py`. Add a cost per written review, a count of reviews that ended
  `capped` or `over_budget`, and the mean tool calls per review, when the trace has `deep`.
- Test: `agentic_lab/tests/test_eval_v2.py`

**Interfaces:**
- Consumes: `trace["deep"]` and `trace["stages"]` (Task 8). Stage rows are already generic (`eval_v2.py:599`).
- Produces: report fields `cost_per_written_review: float | None`, `deep_ended: dict[str, int]` and
  `deep_tool_calls_mean: float | None`, plus one Markdown line: `Deep agent: $X per written review (bar $0.05);
  ended: finished N, capped N, over_budget N; tool calls per review N`.

- [ ] **Step 1: Write the failing test.** `test_deep_report_line`: built from two synthetic `ReviewResult`s with
  `trace["deep"]`, it checks the three fields and the line. Results without `deep` print no line.
- [ ] **Step 2: Run** the lab test command `-k deep_report`. Expected: FAIL.
- [ ] **Step 3: Implement.** Price the cost per written review as `--max-usd` does today: the priced spend, divided
  by the number of non-multiple-choice reviews.
- [ ] **Step 4: Run** the whole lab suite. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "evaluate: deep agent cost and ending lines"`

### Task 11: Docs

**Files:**
- Modify: `agentic/README.md`. A `deep` profile section covering:
  - selection, groups, tools, the budget and `coordinator = false`;
  - the new dependencies, flagged for the team export.
- Modify: `docs/sass_agentic_class_diagram.puml`. Add a `DeepReviewSubgraph` with `Coordinator`, `GroupReviewer`,
  `Workspace` and `Budget`, and call it out in the commit message.
- Modify: `docs/superpowers/specs/2026-11-26-deep-agent-review-design.md`:
  - selection by profile, not `REVIEW_PIPELINE=deep`;
  - the default grouping is the concept line, with skill lines as a table.
- Modify: `CLAUDE.md`. One command line: `$PY -m agentic_lab evaluate --course 2.00-control --through-week 3
  --students 6 --profile deep   # deep agent (coordinator + grouped subagents)`.

- [ ] **Step 1: Write** the changes above.
- [ ] **Step 2: Run** both test suites once more. Expected: PASS.
- [ ] **Step 3: Commit.** `git commit -m "docs: deep profile, class diagram, spec rulings"`

### Task 12: First measured run (after the data rework; needs Justin's go-ahead because it spends money)

- [ ] **Step 1: Reload the standards** in Postgres (`load-standards`), if the rework changed them.
- [ ] **Step 2: Run the baseline.** `evaluate --course 2.00-control --through-week 3 --students 6 --profile deep`
  with `coordinator = false`, once. This is the subagents-only baseline.
- [ ] **Step 3: Run the full deep profile** twice by stage, plus `--through-week 1 --repeat 2` for agreement, with
  `--max-usd` set.
- [ ] **Step 4: Run** `supervised` on the same clean data, twice, for comparison.
- [ ] **Step 5: Write** `docs/evaluations/<date>-deep-vs-supervised-2.00-control-wk3.md`. It covers precision and
  recall by stage, agreement, the cost per written review against $0.05, the ending counts and the duplicate count.
