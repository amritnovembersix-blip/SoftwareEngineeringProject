# Agentic Review MVP: Design

- **Status:** DRAFT (revision 3, 2026-10-05: adds the Jev verification step. Revision 2 narrowed scope to grade-G writing standards and made RAG optional through the Strategy pattern)
- **Author:** Justin Keck
- **Date:** 2026-10-01
- **Builds on:** `docs/superpowers/specs/2026-09-28-repo-structure-and-contracts-design.md` (contracts, schema, grade boundary)

## 1. Goal

Prove the core loop end to end: **pull one essay, have an LLM review the whole essay against the Missouri Learning Writing standards for the student's grade, and report findings.** Then have a separate decision model (**Jev**) estimate how likely each part of the review is to be correct. RAG is available as an optional strategy. Measure the results against labeled synthetic data, and show them in a simple demo.

**Success criteria:**
1. `python -m agentic review <student>` produces a findings report for one synthetic essay.
2. `python -m agentic evaluate` reviews every essay in the classroom and prints precision and recall against the labels. It can do this for each strategy.
3. `review --persist` writes the results to Postgres in the shapes defined by the existing schema.
4. A Streamlit demo shows the essay, the findings, and expected-vs-found results for a chosen student, triggered by a button, with a strategy toggle.

## 2. Scope

**In scope:**
- Synthetic essay generator.
- A loader that loads the writing-standards corpus and its embeddings into pgvector.
- A LangGraph review workflow with two selectable strategies (§5).
- A **verification step** using TypeSafe's Jev decision model, which attaches probabilities to the review without changing it (§5.7).
- A CLI.
- Evaluation against the labels.
- Persistence to Postgres.
- A Streamlit demo harness.

**Deliberately out of scope for the MVP** (the final product still needs them; see `CLAUDE.md`):
- **Chunking.** The LLM reads the whole essay and cites paragraph numbers as evidence. Nothing is split into sentences or paragraphs for separate review.
- **Below-grade standards and regression detection.** The MVP checks only the standards whose grade band contains the course grade.
- **Non-writing standards** (Reading, Speaking/Listening, Reading Foundations).
- **Grammar and conventions.** In this corpus, Language (L) standards end at grade 8, so a grade-9 review can't flag grammar. Say this explicitly in demos.
- Triggers, webhooks, the scheduler and the review policy; the FastAPI service; trend analysis; deep agents; the HTTP mock LMS; Docker-packaging the agentic service.

For the MVP, the agentic code runs in a local Python virtual environment against the Postgres container from `docker-compose.yml`.

## 2.1 Where this runs, and how it stays movable

This MVP is built in **Justin's agentic lab repo**, not the team repo (see "Two repositories" in `CLAUDE.md`). The team backend in `amritnovembersix-blip/SoftwareEngineeringProject` is at a very early stage, so the MVP must not depend on it. Later, the `agentic/` folder is copied as one unit into the team repo's `AgenticAI/` folder through a PR.

That stays cheap because of the **Adapter pattern**. The **Clients** (the review graph and the CLI) depend only on **Target** interfaces. Each outside system is an **Adaptee**, wrapped by an **Adapter**:

| Target (our interface) | Lab Adapter (this MVP) | Its Adaptee | Later Adapter (team repo) |
|---|---|---|---|
| `LMSClient` | `FileLMSClient` | synthetic JSONL files | wraps the team backend's or the mock LMS's API |
| `ResultsWriter` | `PostgresResultsWriter` | the lab Postgres schema (`db/migrations/`) | wraps whatever the team backend exposes for saving findings |
| `ChatModel` | `GeminiChatModel`, `FakeChatModel` | the `google-genai` SDK | unchanged |
| `Embedder` | `GeminiEmbedder`, `FakeEmbedder` | the `google-genai` SDK | unchanged |
| `DecisionModel` | `JevDecisionModel`, `FakeDecisionModel` | the TypeSafe HTTP API (`POST /v1/systemone`) | unchanged |

**Rule:** no module outside an Adapter imports the files, `psycopg`, or `google-genai` directly. Concrete Adapters and the concrete strategy are chosen in one place, `wiring.py`, from `LLM_PROVIDER`, `EMBEDDING_PROVIDER`, `DECISION_PROVIDER`, `FAKE_LLM` and `REVIEW_STRATEGY`. The CLI and the demo ask `wiring.py` for what they need. Swapping an implementation therefore never touches the workflow, the prompts, the evaluation, or the demo.

**Exception, the standards store:** the standards store (`standard` table plus pgvector) belongs to the agent. It stays in an agent-owned Postgres whatever database the team backend uses, so `standards/` uses Postgres directly.

### Code layout (`agentic/`, Python 3.11)

```
agentic/
  pyproject.toml
  src/agentic/
    config.py           settings from .env
    wiring.py           builds the configured Adapters and strategy (the only module that names concrete ones)
    llm/                base.py (ChatModel, Embedder Targets) · gemini.py · fake.py · ratelimit.py
    decisions/          base.py (DecisionModel Target, NoulQuestion) · jev.py · fake.py
    lms/                base.py (LMSClient Target, Course/Submission models) · file_client.py
    results/            base.py (ResultsWriter Target, SaveOutcome) · postgres_writer.py
    standards/          loader.py · repository.py (standards_at_grade, vector search)
    review/             state.py · prompts.py · strategies.py · verify.py · nodes.py · graph.py
    synth/              assignment.py · generate_essays.py
    eval.py
    __main__.py         CLI: load-standards | generate-essays | review | evaluate | seed-demo
  demo/app.py           Streamlit demo harness
  tests/
```

## 3. Inputs

### 3.1 Standards corpus: writing standards only

- **Justin provides** a writing-only version of the MLS ELA corpus with the same columns as the original. It is a **new, versioned file**, e.g. `docs/standards/mls-ela-writing-v1.xlsx`. The original spreadsheet stays unchanged.
- The loader reads whichever file `STANDARDS_FILE` points to. Row counts come from that file; nothing expects a fixed number such as 539.
- For reference: the 9–10 band of the original has **8 Writing standards**, about 335 words in total.

### 3.2 Labels: `data/synthetic/classroom_<version>.jsonl` (default `1.01`)

- **Justin provides `classroom_1.01.jsonl`** in the same format as `classroom_1.00`, with labels drawn **only from writing standards in the student's own grade band**.
- `classroom_1.00` stays in the repo, but is not used by the MVP: 17 of its 27 labels are out of MVP scope.
- **Row format:**
  - `student_hash` (64 hex chars) and `salt`
  - `grade`
  - `meets_all_standards`
  - `underdeveloped`: a list of `{standard, standard_grade, level, level_label, strand, concept, description}`
- **Levels:** 1 Approaching, 2 Developing, 3 Beginning.
- **The reviewer must never read a labels file.** Only the generator and the evaluator read it.
- Every command takes `--classroom <version>` (default `1.01`).

### 3.3 Essays: `data/synthetic/essays_classroom_<version>.jsonl`

The generator (§4) produces this file, and it is committed so the demo and the evaluation are reproducible. One row per student:

```json
{"student_hash": "...", "submission_id": "sub-<first 12 hex of hash>", "attempt": 1,
 "assignment_id": "asg-classroom_<version>-essay1", "course_id": "classroom_<version>",
 "submitted_at": "2026-10-01T15:00:00Z", "paragraphs": ["...", "..."]}
```

The file contains no labels.

## 4. Essay generator (`python -m agentic generate-essays`)

- **One LLM call per student,** all on the same assignment prompt: an argumentative essay of about five paragraphs at the student's grade. The prompt text is stored in `synth/assignment.py`.
- **Instruction to the LLM:** write as a student at that grade. The essay must clearly show each labeled weakness at its severity:
  - Approaching = occasional.
  - Developing = frequent.
  - Beginning = pervasive.

  It must otherwise be proficient writing for that grade, and must never name standards or label its own flaws.
- **Students who meet all standards** get a clean, proficient essay.
- **Output:** structured, as a list of paragraphs.
- **Reruns:** skip students already in the output file, unless `--overwrite` is passed.

## 5. Review workflow (LangGraph)

### 5.1 Grade scope

- The MVP reviews against **standards whose grade band contains the course grade**: `grade_min <= G AND G <= grade_max`. For grade 9, that's the 9–10 band.
- This rule is defined once, as a new SQL function `standards_at_grade(g)`, in a lab migration `db/migrations/V6__standards_at_grade.sql`.
- The existing `standards_in_scope(g)` (grade G and every lower grade) is unchanged and remains the final product's rule.

### 5.2 State (`review/state.py`, a TypedDict held only in memory)

| Key | Type |
|---|---|
| `submission_ref` | course_id, assignment_id, user_id, submission_id, attempt |
| `course_grade` | int |
| `paragraphs` | list[str], numbered from 1 for citation only, never reviewed separately |
| `strategy` | `full` or `rag` |
| `standards` | list[StandardRef]: the standards the essay is assessed against |
| `observations` | list of `{standard_code, paragraph, reason}` |
| `findings` | list[Finding]; after `verify`, each carries `p_correct` |
| `met_standards` | list of `{standard_code, p_met}`: grade-G standards with no finding; `p_met` is filled in by `verify` |
| `verification` | `{status: ok / unavailable / disabled, model, input_tokens}` |
| `dropped` | list of `{stage, reason}` |
| `timings` | dict: step → seconds |

The essay text exists only in `paragraphs`, and only during a run.

### 5.3 Graph

```
fetch → number_paragraphs → select_and_assess (Strategy) → aggregate → verify (Jev)
```

1. **`fetch`:** `LMSClient.get_course(course_id)` returns `grade_level`, and `LMSClient.get_submission(course_id, assignment_id, user_id)` returns the Canvas-shaped submission. The file client renders paragraphs as `<p>…</p>` HTML in `body`, matching the contract.
2. **`number_paragraphs`:** HTML `body` → a list of paragraphs, numbered ¶1…¶n so the LLM can cite evidence. This is **not chunking**: every LLM call sees the whole essay.
3. **`select_and_assess`:** delegates to the configured strategy (§5.4). Output: `standards` and `observations`.
4. **`aggregate`** (no LLM):
   - Groups observations by `standard_code` into Findings: `{standard_code, concept, description, paragraphs (sorted), reasons, observation_count}`.
   - The summary is a template: `"<concept>: weakness noted in ¶2, ¶4."`. It is at most 40 words and contains no essay text.
   - Also builds `met_standards`: every `standards_at_grade(G)` standard that has no finding.
5. **`verify`:** the Jev verification step (§5.7). It only **adds** probabilities and never removes or changes findings.

### 5.4 Strategy pattern: how standards are selected and assessed

`select_and_assess` is the **Context**. `StandardsStrategy` (`review/strategies.py`) is the **Strategy** interface:
`run(paragraphs, course_grade) -> (standards, observations, dropped)`.

There are two **ConcreteStrategies**, selected by `REVIEW_STRATEGY` (default `full`):

**`FullListStrategy` (default, 1 LLM call)**
1. Load every `standards_at_grade(G)` row. That's 8 for grade 9, so all of them fit easily in a prompt.
2. **`assess`** (LLM call, structured output):
   - Input: the whole essay, with numbered paragraphs, plus each standard's code, concept and description.
   - Output: for each standard, `{standard_code, meets: bool, evidence: [{paragraph, reason}]}`.
   - When `meets` is false, there must be at least one evidence item. Each reason is at most 12 words and doesn't quote the essay.
3. Each evidence item where `meets` is false becomes one observation.

**`RagStrategy` (optional, 2 LLM calls + 1 embedding call)**
1. **`analyze`** (LLM call 1): the whole essay → up to 8 writing weaknesses, each `{paragraph, issue}` (at most 25 words, about writing skill, not topic).
2. **`retrieve`:** embed all issues in one batched call, then for each issue run a vector search **restricted to `standards_at_grade(G)`**, top `RETRIEVAL_K` (default 3).
3. **`judge`** (LLM call 2): each issue with its candidates → `{issue_id, standard_code | null, reason}`.
4. Each non-null judgment becomes one observation.

At MVP scope this strategy can't beat `full` on accuracy, because 8 standards already fit in a prompt. It exists to demonstrate RAG and to measure it (§10). It becomes the better choice once scope grows (lower grades, more subjects, Math).

### 5.5 Guards (record a `dropped` entry and continue; never fail the run)

- **Any `standard_code` outside the strategy's allowed set is dropped.** The allowed set is the `standards_at_grade(G)` rows for `full`, and that issue's retrieved candidates for `rag`. This stops the LLM from inventing codes.
- **A paragraph number that doesn't exist in the essay is dropped.**
- **A reason that is blank or over 12 words is dropped.** This matches the database's `word_count` check.
- **`full`:** a `meets: false` entry with no valid evidence left is dropped, and recorded.
- **`rag`:**
  - More than 8 issues are cut down to the first 8.
  - A judgment naming an unknown `issue_id` is dropped.
  - A `null` code means "no matching standard": not an observation, and not counted as dropped.

### 5.6 Failure handling

- **Pacing:** a client-side rate limiter spaces chat calls to stay under `LLM_RPM` (the Gemini 3 Flash free tier allows 10 requests per minute, 250K tokens per minute and 1,500 requests per day). Embedding calls use `EMBEDDING_RPM`.
- LLM and embedding calls also retry on HTTP 429 and 5xx errors, with exponential backoff: 3 attempts, starting at 2 s.
- Any other error fails the run with a clear message. Error messages must never include essay text.

### 5.7 Verification with Jev (`verify` node)

**Purpose:** an independent second opinion on the review, as probabilities. Jev is a decision model, not a text model. It returns typed answers with probabilities and **cannot** produce explanations, so the reasons still come from the reviewer. It is reached only through the `DecisionModel` Target (`decisions/base.py`):

`DecisionModel.noul(state: dict, questions: dict[str, NoulQuestion]) -> dict[str, float]`

This returns P(yes) per question key. `NoulQuestion` has `instructions` (a string or object) and optional `criteria: {true, false}`.

**One request per essay.** The shared **state** is:

```json
{"grade": 9,
 "paragraphs": {"1": "...", "2": "..."},
 "standards": {"9-10.W.3.A.d": {"concept": "...", "description": "..."}},
 "findings": {"9-10.W.3.A.d": {"paragraphs": [2, 4], "reasons": ["..."]}}}
```

The **questions** come in two kinds, both of Jev's `noul` type (a yes/no probability):

| Check | Question key | Asked for | Instructions (object form, referring to state by name) | Result |
|---|---|---|---|---|
| **Finding check** | `finding:<code>` | every finding | "Does the essay in `paragraphs` really show the weakness described in `findings.<code>` for standard `standards.<code>`?" (true = the weakness is clearly present at the cited paragraphs; false = the essay meets this standard there) | `finding.p_correct` |
| **Missed-weakness check** | `met:<code>` | every standard in `met_standards` | "Does the essay in `paragraphs` meet standard `standards.<code>` at grade `grade`?" (true = meets it; false = a clear weakness exists) | `met_standards[i].p_met` |

**Labels only, nothing removed:**
- Findings keep their place and show `p_correct`.
- A met standard with `p_met < JEV_MISS_THRESHOLD` (default 0.5) is shown as a **possible missed weakness** for the teacher to look at. It does not become a finding.
- Choosing better thresholds is what `evaluate`'s calibration report is for (§10).

**Failure is soft:** verification is an add-on, so the review result is never lost because of it.
- `429` and `529` responses are retried with exponential backoff (3 attempts, starting at 2 s).
- If the request still fails, or `VERIFY=0`, the run succeeds with `verification.status = unavailable` (or `disabled`) and no probabilities.

**Cost:** about 1–2K input tokens per essay; output is free. A full 20-essay evaluation costs well under one cent.

**Privacy:** essays are sent to TypeSafe. That's fine for synthetic data. Real student work requires checking TypeSafe's data-retention terms first.

## 6. Models and providers

- `llm/base.py` defines two Targets:
  - `ChatModel.structured(system: str, user: str, schema: type[BaseModel]) -> BaseModel`
  - `Embedder.embed(texts: list[str], kind: "document" | "query") -> list[list[float]]`
- **`llm/gemini.py`** has the Adapters `GeminiChatModel` and `GeminiEmbedder`, which wrap the `google-genai` SDK (the Adaptee). They use structured output with a JSON response schema, and request embeddings with `output_dimensionality = EMBEDDING_DIM` (768).
- **`llm/fake.py`** has `FakeChatModel` and `FakeEmbedder`, which return scripted responses and deterministic embeddings for tests, and for the demo's `FAKE_LLM=1` mode.
- **Model names:** come only from `LLM_MODEL`, `EMBEDDING_MODEL` and `JEV_MODEL`. Nothing is hard-coded.
- **`decisions/jev.py`** has the Adapter `JevDecisionModel`. It wraps the TypeSafe HTTP API (the Adaptee): `POST {JEV_BASE_URL}/v1/systemone` with `Authorization: Bearer {JEV_API_KEY}`, and body `{state, model: JEV_MODEL, questions}` where each question has `type: "noul"`. It returns `answers[key].noul`, and raises on a missing key or a malformed answer. It uses plain `httpx`, not a vendor SDK, which keeps the Adapter small and testable. Reference: `docs/reference/jev/jev-api.md`.
- **`decisions/fake.py`** has `FakeDecisionModel`, which returns scripted probabilities for tests and `FAKE_LLM=1`.
- **Privacy:** Google may use Gemini free-tier inputs. That is acceptable **only because every essay is synthetic.** Real student work must never be sent to a free-tier endpoint.

## 7. Standards loader (`python -m agentic load-standards`)

- **Reads** the file named by `STANDARDS_FILE` (§3.1), its first sheet, with openpyxl.
- **Normalizes** the rows:
  - Strips non-breaking spaces and surrounding whitespace from every cell.
  - Normalizes strand descriptions so that "Speaking/Listening" becomes "Speaking and Listening".
  - Maps grade labels: `"3".."8"` → min = max = n; `"9 to 10"` → 9/10; `"11 to 12"` → 11/12.
- **Builds the embedded text:** `"{strand} · {concept}: {mls_description} {sub_expectation}"`.
- **Writes:**
  - Upserts `standard` rows on `code`.
  - Deletes rows whose code no longer appears in the file. This is safe only before any observation references them; the loader refuses if one does.
  - Embeds rows whose `embedding` is NULL, in batches with `kind="document"`.
  - Rerunning is safe.
- **Expected result:** the `standard` table matches the file exactly, and every `embedding` is non-NULL.

## 8. LMS client (`lms/`)

- **`LMSClient` (the Target)** has two methods: `get_course(course_id)` and `get_submission(course_id, assignment_id, user_id)`. Both return pydantic models with the field names from `contracts/mock-lms-api.yaml` (`Course`, `Submission`).
- **`FileLMSClient`** (an Adapter) reads the essays file and builds the course from the classroom file:
  - `grade_level` = the shared `grade`
  - `subject` = `ela`
  - `id` = `classroom_<version>`
- **The real client** comes later, as a new Adapter behind the same Target. It wraps whatever the team backend or the mock LMS exposes.

## 9. Output

### 9.1 Report

`review` prints a summary and writes `data/local/reports/<submission_id>-<strategy>-<timestamp>.json`, which is git-ignored. The report contains:
- The submission ref, the course grade and the strategy.
- Model names.
- Findings and observations.
- The `dropped` list.
- Timings.

It contains **no essay text and no `rag` issue text**. The issue text is the LLM's paraphrase of the essay and could quote it, so the report only says how many issues there were.

### 9.2 Persistence (`review --persist`, `python -m agentic seed-demo`)

- **`seed-demo`** inserts these rows, and is safe to rerun:
  - `teacher('demo-teacher')`
  - `classroom('classroom_<version>', lms_course_id 'classroom_<version>', grade_level from the file, subject 'ela')`
  - One `student` per hash, with `lms_user_id` = the hash.
  - One `assignment('asg-classroom_<version>-essay1', submission_type 'essay')`.
- **`ResultsWriter` (Target, `results/base.py`):** `save(result: ReviewResult) -> SaveOutcome`, where `SaveOutcome` is `written` or `duplicate`, plus the `review_run_id`.
  - It's called by the **CLI after the graph finishes**, never by a graph node, so the review workflow has no database dependency at all.
  - `evaluate` and the demo don't call it.
- **`PostgresResultsWriter` (the lab Adapter)** implements `save` with the claim → persist protocol from `V4__review_tables.sql`:
  1. Insert a `review_run` (`run_type` `submission_review`, `trigger_type` `manual`, status `running`).
  2. Claim the `submission` row. If the unique key already exists with status `succeeded`, report a duplicate and stop. If it exists with status `failed` or a stale `in_progress`, re-claim it.
  3. In **one transaction**, insert:
     - observations (level `paragraph`, `chunk_index` = cited paragraph − 1)
     - findings (with the template summary)
     - `finding_observation`
     - `finding_standard`

     and set the submission to `succeeded` / `reviewed_at`.
  4. Mark the run `succeeded`. On error, mark the run `failed` with a message under 500 characters that contains no essay text.

## 10. Evaluation (`python -m agentic evaluate`)

- **Runs** the review on every essay in the classroom, without persisting, and compares each set of finding codes with that student's labeled codes.
- **`--strategy full|rag|both`** (default `both`). With `both`, the two strategies run on the same essays and the results are printed side by side. That's the RAG-vs-full-list comparison.
- **Label scope check:** a label whose code isn't in the loaded corpus at the student's grade is reported as "out of MVP scope" and excluded from scoring. With `classroom_1.01` there should be none.
- **Two levels of matching:**
  - **Exact:** the codes are equal.
  - **Concept:** the first four dot-separated parts match (`grade.strand.idea.concept`, e.g. `9-10.W.3.A`).
- **Prints, for each strategy:**
  - micro precision and recall at both levels
  - the false-alarm rate (findings per student) on students who meet all standards
  - LLM calls and wall-clock time
  - a per-student table
- **Saves** the full result to `data/local/reports/eval-<timestamp>.json`.
- **Calibration of the Jev probabilities** (when verification ran), for each strategy:
  - **Finding check:** the truth is whether the finding's concept is in the student's labels. Reports the Brier score (the average squared gap between probability and truth; lower is better) and a 5-bin reliability table (for findings scored about 0.8, were about 80% actually correct?).
  - **Missed-weakness check:** the truth is whether the standard is *not* in the labels. Same metrics. Also reports **miss recall**: of the labeled weaknesses the review missed, how many were flagged as possible misses at `JEV_MISS_THRESHOLD`.
  - **Threshold table:** precision and recall of findings if those below a cutoff (0.3, 0.5, 0.7) were hidden. This is evidence for choosing a cutoff later.
- **Optional:** `--students N` limits the run to the first N students. Cost: `full` is 1 chat call per essay and `rag` is 2, so `both` on 20 essays is about 60 chat calls, roughly 6–7 minutes at 10 requests per minute. Verification adds 1 Jev request per essay for each strategy; those aren't limited by Gemini's 10 requests per minute.

## 11. Streamlit demo (`agentic/demo/app.py`)

This is a **demo harness, not the product UI.** The real dashboards are the React frontend.

**Layout:**
- **Header:** a student picker (each option shows a short hash and whether the student meets all standards), a **strategy toggle** (Full list / RAG), and a **Run review** button.
- **Left panel:** the essay, with numbered paragraphs (¶1…).
- **Right panel:** the findings. Each shows the standard code and concept, the paragraph numbers, the reasons, and a **P(correct)** badge from the finding check. Below them, a **Possible missed weaknesses** list shows met standards whose `p_met` is below the threshold. If verification was unavailable, the panel says so.
- **Bottom strip:**
  - Expected (labels) vs found, as ✓ hits, ✗ misses and + extras, at the concept level.
  - A collapsible step trace with timings, streamed from `graph.stream()`. For `rag` it also shows the retrieved candidate codes for each issue, which makes the RAG step visible.
- **Footer note:** "MVP scope: grade-level writing standards only; grammar and below-grade gaps are not checked."

**Behavior:**
- **Data source:** it calls the review graph in-process. The labels are read **only for the comparison strip**, after the review has finished.
- **`FAKE_LLM=1`:** uses the fake Adapters, so the demo can be rehearsed with no API calls.
- **Run with:** `streamlit run agentic/demo/app.py`.

## 12. Configuration (`.env`, adds to `.env.example`)

| Variable | Example value |
|---|---|
| `LLM_PROVIDER` | `gemini` |
| `LLM_MODEL` | Gemini 3 Flash. Confirm the exact API model ID at build time |
| `LLM_RPM` | `10` |
| `LLM_API_KEY` | |
| `EMBEDDING_PROVIDER` | `gemini` |
| `EMBEDDING_MODEL` | e.g. `gemini-embedding-001` |
| `EMBEDDING_API_KEY` | may be the same key |
| `EMBEDDING_DIM` | `768` |
| `EMBEDDING_RPM` | `10`. Conservative until the embedding limits are confirmed |
| `DATABASE_URL_LOCAL` | `postgresql://sass:change-me@localhost:5432/sass`, for code running on the host rather than in compose |
| `STANDARDS_FILE` | `docs/standards/mls-ela-writing-v1.xlsx` |
| `REVIEW_STRATEGY` | `full` (or `rag`) |
| `RETRIEVAL_K` | `3` |
| `DECISION_PROVIDER` | `jev` (or `fake`) |
| `JEV_API_KEY` | (already in `.env.example`) |
| `JEV_BASE_URL` | `https://api.typesafe.ai` |
| `JEV_MODEL` | `jev-latest` |
| `JEV_MISS_THRESHOLD` | `0.5` |
| `VERIFY` | `1` (`0` skips the verify step) |
| `FAKE_LLM` | `0` (`1` also uses `FakeDecisionModel`) |

## 13. Testing

- **Unit tests** (no network, fake LLM and fake embedder):
  - HTML → numbered paragraphs.
  - Each strategy's guards (§5.5).
  - `FullListStrategy` and `RagStrategy` end to end with scripted LLM responses.
  - Aggregation.
  - The graph with each strategy.
  - Eval metrics: exact, concept, false alarms, the out-of-scope label check, and the two-strategy comparison.
  - Calibration math: Brier score, reliability bins, miss recall, the threshold table.
  - `verify`: request building (state shape, question keys, both checks), mapping answers back to findings and met standards, the threshold flag, and soft failure (an unavailable model leaves the review intact).
  - `JevDecisionModel` against a stubbed HTTP transport: request URL, headers and body; parsing `answers[key].noul`; retry on 429/529; errors on a missing answer key.
  - The loader's normalizer.
  - The generator's prompt assembly and its skip/overwrite behavior.
- **Tests against the real data:**
  - The loader reads `STANDARDS_FILE`.
  - Every code in the classroom labels file exists in it at the student's grade.
- **Adapter tests:** each Adapter is tested against its Target's expected behavior, so a future Adapter (e.g. one for the team backend) can reuse the same tests.
- **Dependency check:** a test fails if `review/`, `eval.py`, `__main__.py` or `demo/` import `psycopg`, `google.genai`, `httpx`, or a concrete Adapter module. Only `wiring.py` may import concrete Adapters. (`standards/` is the documented exception, §2.1.)
- **Integration tests** (need Docker Postgres; marked `db`):
  - `standards_at_grade(9)` returns only 9–10 rows; `(8)` returns no 9–10 rows.
  - Loading with the fake embedder makes the table match the file, and a reload with a row removed deletes it.
  - RAG retrieval returns ≤ k results, all from `standards_at_grade(G)`.
  - Persist writes the expected rows; a duplicate attempt is reported and not written twice; a failed run leaves no observations behind.
- **Live smoke tests** (marked `live`):
  - One real review per strategy against Gemini. Skipped when `LLM_API_KEY` is unset.
  - One real Jev request. Skipped when `JEV_API_KEY` is unset.
- **Streamlit:** an `AppTest` smoke test in `FAKE_LLM=1` mode. It picks a student, toggles the strategy, clicks Run, and checks that the findings panel renders.

## 14. Open items

1. **Justin to provide** the writing-only standards file (§3.1) and `classroom_1.01.jsonl` (§3.2). Building can start before they exist: the tests use small fixtures, and the loader and generator are written against the formats above.
2. **Gemini model IDs:** confirm the exact model ID for Gemini 3 Flash, plus the embedding model's limits, at build time. Then record them in `.env.example`.
3. **No quality target yet.** The first evaluation run sets the baseline, including the first calibration numbers for Jev.
4. **Probabilities are not persisted in the MVP.** `p_correct` and possible misses appear in the report and the demo only. Persisting them needs a schema change (e.g. a `p_correct` column on `finding`), deferred until the calibration results show they're worth storing.
