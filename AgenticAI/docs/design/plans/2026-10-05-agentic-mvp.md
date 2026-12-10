# Agentic Review MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the agentic review MVP in `agentic/`: a LangGraph workflow that reviews a synthetic essay against the grade-G writing standards (full-list strategy by default, RAG optional), verifies the review with Jev, and is driven by a CLI (review, evaluate, persist) and a Streamlit demo.

**Architecture:** The Clients (graph nodes, CLI, demo) depend only on Target interfaces: `ChatModel`, `Embedder`, `DecisionModel`, `LMSClient`, `ResultsWriter`. Adapters wrap Gemini, TypeSafe/Jev, local files and Postgres. `wiring.py` is the only module that names concrete Adapters. Standards selection is a Strategy (`FullListStrategy` or `RagStrategy`). The standards store (`standards/`) uses Postgres directly. Everything is test-first, with fakes, and network calls only in tests marked `live`.

**Tech Stack:** Python 3.11, langgraph, google-genai, httpx, psycopg 3 + pgvector, pydantic 2, openpyxl, python-dotenv, streamlit, and pytest. The data tier is Postgres 16 + pgvector from `docker-compose.yml`.

**Spec:** `docs/superpowers/specs/2026-10-01-agentic-mvp-design.md` (revision 3)

**Branch:** `feature/agentic-mvp` (already checked out). Don't push.

## Global Constraints

- **Package root:** `agentic/`, src layout `agentic/src/agentic/`, tests in `agentic/tests/`.
- **Commands** run from the repo root with `PY=agentic/.venv/Scripts/python`. The default test run is `$PY -m pytest agentic/tests -q`.
- **No essay text** in any persisted row, report file, log line or exception message. Nothing persists the RAG issue text either.
- **Reasons** are 1–12 words. Whitespace (spaces, tabs, newlines) separates words, and leading/trailing whitespace is ignored, the same as the DB `word_count()`. Finding summaries are 1–40 words.
- **Paragraphs** are numbered from 1 for people and the LLM; the DB stores `chunk_index = paragraph - 1` with level `paragraph`.
- **Grade scope for the MVP** is `standards_at_grade(g)`: `grade_min <= g AND g <= grade_max`. Don't modify `standards_in_scope`.
- **Model names and endpoints come from env only:** `LLM_MODEL`, `EMBEDDING_MODEL`, `JEV_MODEL` (default `jev-latest`), and `JEV_BASE_URL` (default `https://api.typesafe.ai`).
- **Rate limits and retries:**
  - Chat calls are paced to `LLM_RPM` (default 10), and embedding calls to `EMBEDDING_RPM` (default 10).
  - Retries use 3 attempts with exponential backoff starting at 2 s.
  - Gemini calls retry on 429/5xx; Jev calls retry on 429/529.
- **Defaults:**
  - `REVIEW_STRATEGY=full`, `RETRIEVAL_K=3`, RAG max issues 8.
  - `JEV_MISS_THRESHOLD=0.5`, `VERIFY=1`.
  - `CLASSROOM=1.01`, `EMBEDDING_DIM=768`.
- **Jev request:** `POST {JEV_BASE_URL}/v1/systemone`, header `Authorization: Bearer {JEV_API_KEY}`, body `{"state", "model", "questions"}`, and every question has `"type": "noul"`. The answer is read from `answers[key].noul` (reference: `docs/reference/jev/jev-api.md`).
- **Question keys:** `finding:<code>` and `met:<code>`.
- **Import rule:** only `wiring.py` imports concrete Adapter modules (`llm.gemini`, `llm.fake`, `decisions.jev`, `decisions.fake`, `lms.file_client`, `results.postgres_writer`, `standards.repository`, `standards.fake`). `review/`, `eval.py`, `demo_view.py`, `__main__.py` and `demo/app.py` must not import those, nor `psycopg`, `google.genai` or `httpx`.
- **Commits** end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **`review` given a student prefix that matches zero or several students** must print a clear message and exit non-zero, with no traceback. Pinned in Task 10 (`test_review_unknown_or_ambiguous_student`).
2. **The full-list assessment omits a standard or repeats one.** An omitted standard is recorded in `dropped` (`not_assessed`) and is not treated as a finding. For a repeated one, only the first is used, and the duplicate is recorded. Pinned in Task 6 (`test_full_list_omitted_and_duplicate_standards`).
3. **Messy essay HTML** (`<p>&nbsp;</p>`, `<br>`, inline `<em>`, entities, no `<p>` at all) must give clean, consecutively numbered paragraphs. Pinned in Task 4 (`test_html_to_paragraphs_messy_html`).
4. **Jev answers missing a key, or holding a value outside [0, 1].** The affected items get `None`, the rest are applied, and the run never fails. Pinned in Task 7 (`test_verify_partial_or_invalid_answers`).
5. **Re-running `review --persist` for an attempt that's already saved** reports a duplicate and exits 0, without writing duplicate rows. Pinned in Task 11 (`test_save_duplicate_attempt`) and Task 10 (CLI message).

---

## File Structure

| Path | Responsibility |
|---|---|
| `agentic/pyproject.toml` | Package, deps, pytest config (markers `db`, `live`) |
| `agentic/src/agentic/config.py` | `Settings` from repo-root `.env` |
| `agentic/src/agentic/models.py` | Shared pydantic models (`StandardRef`, `Observation`, `Finding`, `MetStandard`, `Dropped`, `SubmissionRef`, `Verification`, `ReviewResult`) and `word_count()` |
| `agentic/src/agentic/dataset.py` | Synthetic file formats: label rows, essay rows, paths, student lookup |
| `agentic/src/agentic/llm/` | `base.py` Targets · `ratelimit.py` (RateLimiter, call_with_retries) · `gemini.py` · `fake.py` |
| `agentic/src/agentic/decisions/` | `base.py` Target · `jev.py` · `fake.py` |
| `agentic/src/agentic/lms/` | `base.py` Target + `Course`/`Submission` · `file_client.py` |
| `agentic/src/agentic/standards/` | `loader.py` (xlsx → rows → DB + embeddings) · `repository.py` (`PostgresStandards`) |
| `agentic/src/agentic/review/` | `state.py` · `prompts.py` · `strategies.py` · `verify.py` · `nodes.py` · `graph.py` |
| `agentic/src/agentic/results/` | `base.py` Target · `postgres_writer.py` · `seed.py` |
| `agentic/src/agentic/synth/` | `assignment.py` · `generate_essays.py` |
| `agentic/src/agentic/reports.py` | JSON review report writer (no essay text) |
| `agentic/src/agentic/eval.py` | Metrics, calibration, evaluation runner |
| `agentic/src/agentic/demo_view.py` | Pure helpers for the demo (comparison strip) |
| `agentic/src/agentic/wiring.py` | Builds Adapters, strategy, and the `Reviewer` |
| `agentic/src/agentic/__main__.py` | CLI |
| `agentic/demo/app.py` | Streamlit demo |
| `agentic/tests/fakes.py` | `InMemoryStandards`, fixture builders |
| `db/migrations/V6__standards_at_grade.sql` | MVP grade-band function |

---

### Task 1: Package scaffold, settings, shared models, Target interfaces, import rule

**Files:**
- Create:
  - `agentic/pyproject.toml`
  - `agentic/src/agentic/__init__.py`
  - `agentic/src/agentic/config.py`
  - `agentic/src/agentic/models.py`
  - `agentic/src/agentic/llm/__init__.py`, `agentic/src/agentic/llm/base.py`
  - `agentic/src/agentic/decisions/__init__.py`, `agentic/src/agentic/decisions/base.py`
  - `agentic/src/agentic/lms/__init__.py`, `agentic/src/agentic/lms/base.py`
  - `agentic/src/agentic/results/__init__.py`, `agentic/src/agentic/results/base.py`
  - `agentic/src/agentic/review/__init__.py`
- Test:
  - `agentic/tests/conftest.py`
  - `agentic/tests/test_config.py`
  - `agentic/tests/test_models.py`
  - `agentic/tests/test_import_rule.py`
- Modify: `.env.example` (append the MVP variables)

**Interfaces:**
- Produces:
  - `config.REPO_ROOT: Path` (`Path(__file__).resolve().parents[3]`) and `Settings` (pydantic model). Fields, with defaults:
    - `llm_provider="gemini"`, `llm_model=""`, `llm_api_key=""`, `llm_rpm=10`
    - `embedding_provider="gemini"`, `embedding_model=""`, `embedding_api_key=""`, `embedding_dim=768`, `embedding_rpm=10`
    - `decision_provider="jev"`, `jev_api_key=""`, `jev_base_url="https://api.typesafe.ai"`, `jev_model="jev-latest"`, `jev_miss_threshold=0.5`, `verify=True`
    - `fake_llm=False`, `review_strategy="full"`, `retrieval_k=3`
    - `database_url_local="postgresql://sass:change-me@localhost:5432/sass"`
    - `standards_file=REPO_ROOT/"docs/standards/mls-ela-writing-v1.xlsx"`, `data_dir=REPO_ROOT/"data/synthetic"`, `reports_dir=REPO_ROOT/"data/local/reports"`, `classroom="1.01"`
  - `Settings.load(env_file: Path | None = REPO_ROOT/".env") -> Settings`. Reads the upper-case env names (`LLM_PROVIDER`, …, plus `DATABASE_URL_LOCAL`, `STANDARDS_FILE`, `DATA_DIR`, `REPORTS_DIR`, `CLASSROOM`), with the environment overriding the file. Relative paths resolve against `REPO_ROOT`. Booleans accept `1/0/true/false`.
  - `models.word_count(text: str) -> int`
  - `StandardRef(code: str, concept: str, description: str, grade_min: int, grade_max: int)`
  - `Observation(standard_code: str, paragraph: int, reason: str)`
  - `Finding(standard_code: str, concept: str, description: str, paragraphs: list[int], reasons: list[str], observation_count: int, summary: str, p_correct: float | None = None)`
  - `MetStandard(standard_code: str, concept: str, p_met: float | None = None, possible_miss: bool = False)`
  - `Dropped(stage: str, reason: str)`
  - `SubmissionRef(course_id: str, assignment_id: str, user_id: str, submission_id: str, attempt: int, submitted_at: datetime | None = None)`. `fetch` fills in `submitted_at`
  - `Verification(status: Literal["ok","unavailable","disabled"], model: str | None = None, input_tokens: int | None = None)`
  - `ReviewResult(submission_ref: SubmissionRef, course_grade: int, strategy: Literal["full","rag"], standards: list[StandardRef], observations: list[Observation], findings: list[Finding], met_standards: list[MetStandard], dropped: list[Dropped], verification: Verification, timings: dict[str, float], llm_calls: int, trace: dict)`
  - `llm.base`: `ChatModel` Protocol, with `model_name: str` and `structured(system: str, user: str, schema: type[T]) -> T`. `Embedder` Protocol, with `model_name: str` and `embed(texts: list[str], kind: Literal["document","query"]) -> list[list[float]]`.
  - `decisions.base`:
    - `NoulQuestion(instructions: str | dict, criteria: dict[str, str] | None = None)`
    - `NoulResult(probabilities: dict[str, float], model: str, input_tokens: int)`
    - `DecisionModel` Protocol: `noul(state: dict, questions: dict[str, NoulQuestion]) -> NoulResult`
    - `DecisionError(Exception)`
  - `lms.base`:
    - `Course(id: str, name: str, subject: Literal["ela","math"], grade_level: int)`
    - `Submission(id: str, user_id: str, assignment_id: str, attempt: int, body: str, submitted_at: datetime, workflow_state: str = "submitted", late: bool = False, missing: bool = False, excused: bool = False)`
    - `LMSClient` Protocol: `get_course(course_id) -> Course` and `get_submission(course_id, assignment_id, user_id) -> Submission`
  - `results.base`: `SaveOutcome(status: Literal["written","duplicate"], review_run_id: str)`, and the `ResultsWriter` Protocol: `save(result: ReviewResult) -> SaveOutcome`
  - `conftest.py`: registers markers `db` and `live`. The `db` tests are skipped (with a reason) when `psycopg.connect(settings.database_url_local)` fails.

- [ ] **Step 1: Write `agentic/pyproject.toml` and create the venv**
  - **Dependencies:** `langgraph>=0.2`, `google-genai>=1.0`, `httpx>=0.27`, `psycopg[binary]>=3.2`, `pgvector>=0.3`, `pydantic>=2.7`, `python-dotenv>=1.0`, `openpyxl>=3.1`, `streamlit>=1.40`
  - **Dev extra:** `pytest>=8`
  - **`[tool.pytest.ini_options]`:** `testpaths=["tests"]`, `pythonpath=["src"]`, `markers=["db: needs local Postgres", "live: calls real external APIs"]`, `addopts="-m 'not live'"`

  Then run:
  ```bash
  python -m venv agentic/.venv && agentic/.venv/Scripts/python -m pip install -e "agentic[dev]"
  ```
  Expected: the install completes.

- [ ] **Step 2: Write failing tests**
  - **`test_config.py`:**
    - `test_defaults`: `Settings.load(env_file=None)` with a clean env (monkeypatch deletes the vars) gives `review_strategy=="full"`, `jev_base_url=="https://api.typesafe.ai"`, `jev_model=="jev-latest"`, `classroom=="1.01"`, `verify is True`, `jev_miss_threshold==0.5`.
    - `test_env_overrides`: `VERIFY=0`, `FAKE_LLM=1`, `RETRIEVAL_K=5` give `verify is False`, `fake_llm is True`, `retrieval_k==5`.
  - **`test_models.py`:**
    - `test_word_count`: `word_count("  a\tb\nc  ")==3`, `word_count(" \t\n")==0`, `word_count("one two three four five six seven eight nine ten eleven twelve\n")==12`.
  - **`test_import_rule.py`:**
    - `test_clients_do_not_import_adapters_or_sdks`: use `ast` to collect imports from every `.py` under `src/agentic/review/`, plus `src/agentic/eval.py`, `src/agentic/demo_view.py`, `src/agentic/__main__.py` and `demo/app.py` (skip files that don't exist yet). Assert none starts with `psycopg`, `google.genai`, `google`, `httpx`, or a concrete Adapter module in Global Constraints.

- [ ] **Step 3: Run them**
  Run: `$PY -m pytest agentic/tests -q`
  Expected: FAIL (ImportError for `agentic.config`, `agentic.models`). The import-rule test passes vacuously for now.

- [ ] **Step 4: Implement** the `config.py`, `models.py` and base modules listed above. Append the spec §12 variables to `.env.example` (keep the existing lines).

- [ ] **Step 5: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.

- [ ] **Step 6: Commit**
  ```bash
  git add agentic .env.example
  git commit -m "Scaffold agentic package: settings, shared models, Target interfaces, import rule

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
  ```

---

### Task 2: Pacing and retries, Gemini Adapters, chat/embedding fakes

**Files:**
- Create: `agentic/src/agentic/llm/ratelimit.py`, `agentic/src/agentic/llm/gemini.py`, `agentic/src/agentic/llm/fake.py`
- Test: `agentic/tests/llm/test_ratelimit.py`, `agentic/tests/llm/test_gemini.py`, `agentic/tests/llm/test_fake.py`

**Interfaces:**
- Consumes: `ChatModel`, `Embedder` (Task 1)
- Produces:
  - `RateLimiter(rpm: int, clock=time.monotonic, sleep=time.sleep)` with `.acquire() -> None`. Calls are spaced at least `60/rpm` s apart.
  - `call_with_retries(fn: Callable[[], T], is_retryable: Callable[[Exception], bool], attempts=3, base_delay=2.0, sleep=time.sleep) -> T`, with delays 2 s, 4 s.
  - `GeminiChatModel(model: str, api_key: str, rpm: int, client=None)` (where `client` is a `google.genai.Client` or a stub). `structured()` calls `client.models.generate_content(model=..., contents=user, config=GenerateContentConfig(system_instruction=system, response_mime_type="application/json", response_schema=schema))` and returns `response.parsed` (validated with `schema.model_validate` when it's a dict).
  - `GeminiEmbedder(model: str, api_key: str, dim: int, rpm: int, client=None)`. `embed()` calls `client.models.embed_content(model=..., contents=texts, config=EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"|"RETRIEVAL_QUERY", output_dimensionality=dim))` and returns `[e.values for e in result.embeddings]`. It batches 100 texts per call.
  - Retryable for Gemini means an exception with an HTTP status `code` attribute of 429 or ≥500.
  - `FakeChatModel(handlers: dict[type, Callable[[str, str], BaseModel]], model_name="fake-chat")`. It records `calls: list[tuple[type, str, str]]` and raises `KeyError` for an unscripted schema.
  - `FakeEmbedder(dim=768, model_name="fake-embed")`. Embeddings are deterministic: the same text gives the same vector and different texts give different vectors (seeded from a sha256 of the text), and they're unit-normalized.

- [ ] **Step 1: Write failing tests**
  - `test_ratelimit.py`:
    - `test_spacing`: with a fake clock and a recording sleep, three `acquire()` calls at rpm 10 sleep a total of about 12 s.
    - `test_retries_then_succeeds`: fails twice with a retryable error, then returns the value; sleeps `[2.0, 4.0]`.
    - `test_non_retryable_raises_immediately`.
    - `test_gives_up_after_three_attempts`.
  - `test_gemini.py` (stub client objects, no network):
    - `test_structured_passes_schema_and_system_and_returns_parsed`.
    - `test_embed_kinds_map_to_task_types_and_dimensions`.
    - `test_embed_batches_over_100`: 150 texts produce 2 calls.
    - `test_retry_on_429`.
  - `test_fake.py`:
    - `test_fake_embedder_deterministic_and_unit_length`.
    - `test_fake_chat_scripted_and_records_calls`.
    - `test_fake_chat_unscripted_raises`.
- [ ] **Step 2: Run** `$PY -m pytest agentic/tests/llm -q`. Expected: FAIL (modules missing).
- [ ] **Step 3: Implement** the three modules per the interfaces.
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with the message `Add rate limiting/retries, Gemini Adapters, chat/embed fakes` plus the trailer.

---

### Task 3: Jev Adapter and decision fake

**Files:**
- Create: `agentic/src/agentic/decisions/jev.py`, `agentic/src/agentic/decisions/fake.py`
- Test: `agentic/tests/decisions/test_jev.py`, `agentic/tests/decisions/test_fake.py`

**Interfaces:**
- Consumes: `DecisionModel`, `NoulQuestion`, `NoulResult`, `DecisionError` (Task 1); `call_with_retries` (Task 2)
- Produces:
  - `JevDecisionModel(api_key: str, base_url: str, model: str, transport: httpx.BaseTransport | None = None, sleep=time.sleep)`.
    - `noul()` POSTs `{base_url}/v1/systemone` with JSON `{"state": state, "model": model, "questions": {k: {"type": "noul", "instructions": q.instructions, **({"criteria": q.criteria} if q.criteria else {})}}}`.
    - It retries on 429/529.
    - It raises `DecisionError(f"jev http {status}")` for other non-2xx statuses. The message is never the request body.
    - It returns `NoulResult(probabilities={k: answers[k]["noul"] for keys present}, model=resp["model"], input_tokens=resp["usage"]["input_tokens"])`.
    - It does **not** validate the range or missing keys; `verify` handles those (Task 7).
  - `FakeDecisionModel(probabilities: dict[str, float] | Callable[[str], float], model="fake-jev")`. It records `calls`.

- [ ] **Step 1: Write failing tests** using `httpx.MockTransport`:
  - `test_request_shape`:
    - The URL is `https://api.typesafe.ai/v1/systemone` and the `Authorization` header is `Bearer k`.
    - The body has `model=="jev-latest"`, each question has `type=="noul"`, and `criteria` is omitted when it's None.
  - `test_parses_noul_answers_and_usage`, using the docs' example response (`{"model":"jev-1.13.0","answers":{"is_urgent":{"type":"noul","noul":0.95}},"usage":{"input_tokens":296,"output_tokens":20}}`).
  - `test_retries_429_and_529_then_succeeds`, with sleeps `[2.0, 4.0]`.
  - `test_422_raises_decision_error_without_echoing_state`: the state contains `"SECRET ESSAY"`, and that string is not in `str(exc)`.
  - `test_fake_decision_model_scripted`.
- [ ] **Step 2: Run** `$PY -m pytest agentic/tests/decisions -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with `Add Jev DecisionModel Adapter and fake` plus the trailer.

---

### Task 4: Dataset formats, FileLMSClient, HTML → paragraphs

**Files:**
- Create: `agentic/src/agentic/dataset.py`, `agentic/src/agentic/lms/file_client.py`, `agentic/src/agentic/review/nodes.py` (only `html_to_paragraphs` for now)
- Test: `agentic/tests/test_dataset.py`, `agentic/tests/lms/test_file_client.py`, `agentic/tests/review/test_paragraphs.py`, `agentic/tests/fakes.py` (fixture builders)

**Interfaces:**
- Consumes: `Course`, `Submission`, `LMSClient` (Task 1)
- Produces:
  - `dataset.labels_path(data_dir, version) -> Path` (`classroom_<v>.jsonl`) and `essays_path(data_dir, version) -> Path` (`essays_classroom_<v>.jsonl`).
  - `LabelRow(student_hash, salt, grade: int, meets_all_standards: bool, underdeveloped: list[Underdeveloped])`, where `Underdeveloped` has `standard`, `standard_grade`, `level: int`, `level_label`, `strand`, `concept`, `description`.
  - `EssayRow(student_hash, submission_id, attempt: int, assignment_id, course_id, submitted_at: datetime, paragraphs: list[str])`.
  - `load_labels(data_dir, version) -> list[LabelRow]` and `load_essays(data_dir, version) -> list[EssayRow]`. A missing file raises `FileNotFoundError` with the path.
  - `classroom_grade(data_dir, version) -> int`. Raises `ValueError` if the rows disagree.
  - `course_id(version) -> str` (`"classroom_<v>"`) and `assignment_id(version) -> str` (`"asg-classroom_<v>-essay1"`).
  - `resolve_student(essays: list[EssayRow], prefix: str) -> EssayRow`. Raises `LookupError("no student matches ...")` or `LookupError("ambiguous: N students match ...")`.
  - `FileLMSClient(data_dir: Path, version: str)` implements `LMSClient`:
    - The course is `Course(id=course_id(v), name=f"Classroom {v}", subject="ela", grade_level=classroom_grade(...))`.
    - The submission `body` is `"".join(f"<p>{html.escape(p)}</p>")`.
    - It reads **only** `grade` from the labels file.
  - `html_to_paragraphs(body: str) -> list[str]`:
    - Uses stdlib `html.parser`.
    - Text inside each `<p>` becomes one paragraph, with tags stripped, entities unescaped, `&nbsp;` turned into a space and whitespace collapsed. Empty paragraphs are dropped.
    - If there are no `<p>` tags, it splits on blank lines.
  - `tests/fakes.py`: `write_labels(tmp_path, version, rows)` and `write_essays(tmp_path, version, rows)`, which build fixtures; `label_row(...)`/`essay_row(...)` give sensible defaults.

- [ ] **Step 1: Write failing tests**
  - `test_round_trip_labels_and_essays`.
  - `test_classroom_grade_mismatch_raises`.
  - `test_resolve_student_unique_prefix`.
  - `test_resolve_student_unknown_and_ambiguous`.
  - `test_file_lms_course_and_submission`: grade 9, `subject=="ela"`, and the body round-trips through `html_to_paragraphs` to the original paragraphs, including paragraphs that contain `<`, `&` and quotes.
  - `test_course_has_no_label_data`: `Course.model_fields` has no `underdeveloped`.
  - `test_html_to_paragraphs_messy_html` (Review Focus 3): `"<p>&nbsp;</p><p>One <em>two</em>&amp; three</p><br><p> Four\n five </p>"` gives `["One two & three", "Four five"]`, and `"A.\n\nB."` gives `["A.", "B."]`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with `Add synthetic dataset formats, FileLMSClient, HTML paragraph split` plus the trailer.

---

### Task 5: Standards: V6 migration, loader, Postgres repository

**Files:**
- Create: `db/migrations/V6__standards_at_grade.sql`, `agentic/src/agentic/standards/__init__.py`, `agentic/src/agentic/standards/loader.py`, `agentic/src/agentic/standards/repository.py`
- Modify: `db/tests/verify_schema.sql` (add section 14 before the final `SELECT`)
- Test: `agentic/tests/standards/test_loader_normalize.py`, `agentic/tests/standards/test_loader_db.py` (`db`), `agentic/tests/standards/test_repository.py` (`db`), `agentic/tests/test_real_data.py`

**Interfaces:**
- Consumes: `StandardRef`, `Embedder`, `FakeEmbedder` (Tasks 1–2)
- Produces:
  - SQL `standards_at_grade(course_grade integer) RETURNS SETOF standard`, `LANGUAGE sql STABLE`, `WHERE grade_min <= course_grade AND course_grade <= grade_max`.
  - `loader.read_xlsx(path: Path) -> list[dict[str, object]]`: first sheet, header row as keys.
  - `loader.grade_range(label: str) -> tuple[int, int]`: `"3"`→(3,3), `"9 to 10"`→(9,10), `"11 to 12"`→(11,12). Anything else raises `ValueError`.
  - `loader.StandardRow(code, grade, grade_min, grade_max, strand_code, strand, big_idea, concept, description, sub_expectation | None)`.
  - `loader.normalize_rows(raw: list[dict]) -> list[StandardRow]`:
    - Column mapping: code ← `MLS Code`, grade ← `Grade`, strand_code ← `Strand`, strand ← `Strand Description`, big_idea ← `Theme/Big Idea Description`, concept ← `Concept Description`, description ← `MLS Description`, sub_expectation ← `Sub expectation`.
    - Every cell is stringified, has `\xa0` replaced with a space and is stripped.
    - `"Speaking/Listening"` becomes `"Speaking and Listening"`.
    - Empty → None for `sub_expectation`.
    - Rows without a code are skipped.
  - `loader.embed_text(row) -> str` = `f"{strand} · {concept}: {description} {sub_expectation or ''}".strip()`.
  - `loader.load(conn, rows, embedder: Embedder, batch: int = 50) -> LoadReport(upserted: int, deleted: int, embedded: int)`:
    - Upserts on `code`. When text fields change, it sets `embedding = NULL` so the row is re-embedded.
    - Deletes codes that aren't in `rows`, unless an `observation` references them; in that case it raises `ValueError` and deletes nothing.
    - Embeds rows with a NULL embedding, `kind="document"`.
    - Uses `with conn.transaction()` and never `conn.commit()`.
  - `repository.PostgresStandards(conn)`:
    - `at_grade(grade: int) -> list[StandardRef]` (ordered by code).
    - `search(query_embedding: list[float], grade: int, k: int) -> list[StandardRef]`: `FROM standards_at_grade(%s) WHERE embedding IS NOT NULL ORDER BY embedding <=> %s LIMIT %s`, using `pgvector.psycopg.register_vector`.
  - `standards/fake.py`: `InMemoryStandards(rows: list[StandardRef], embedder: Embedder)`, with the same two methods (embeds `loader.embed_text`-style text for each row once, cosine distance). Also `demo_standards() -> list[StandardRef]`, the 8 grade 9–10 writing standards (codes `9-10.W.1.A.a`, `.b`, `9-10.W.2.A`, `9-10.W.3.A.a`–`.e`, with concepts and descriptions copied from the corpus).
  - `tests/fakes.py` adds `xlsx_fixture(tmp_path, rows: list[dict]) -> Path` (writes a workbook with the spreadsheet's headers).
  - A `db_conn` fixture in `conftest.py`: `psycopg.connect(settings.database_url_local)` (autocommit off) with `register_vector`. It yields, then always `rollback()` and closes.

- [ ] **Step 1: Write the failing SQL test** by appending section 14 to `db/tests/verify_schema.sql`:
  - Insert standards with bands 7–7, 8–8, 9–10, 11–12.
  - `expect_count('SELECT count(*) FROM standards_at_grade(9)', 1, 'grade 9: only the 9-10 band')`
  - `(10)` → 1
  - `(8)` → 1 (only 8–8)
  - `(12)` → 1
  - `(2)` → 0
- [ ] **Step 2: Run the SQL test.**
  ```bash
  docker compose up -d --wait postgres
  docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db/tests/verify_schema.sql
  ```
  Expected: FAIL `function standards_at_grade(integer) does not exist`.
- [ ] **Step 3: Write V6, apply it, and rerun the SQL test.**
  ```bash
  docker compose up --exit-code-from flyway flyway
  ```
  Expected: Flyway reports `Successfully applied 1 migration` and the SQL suite ends with `ALL SCHEMA CHECKS PASSED`.
- [ ] **Step 4: Write failing Python tests**
  - **Normalizer:**
    - `test_grade_range_labels`.
    - `test_grade_range_rejects_unknown`.
    - `test_normalize_strips_nbsp_and_merges_speaking_listening`.
    - `test_normalize_skips_rows_without_code`.
    - `test_embed_text_format`.
  - **`db` tests:**
    - `test_load_upserts_embeds_and_is_rerunnable`: the second run embeds 0.
    - `test_load_deletes_removed_codes`.
    - `test_load_refuses_delete_when_referenced`: insert a minimal observation chain.
    - `test_at_grade_returns_only_band`.
    - `test_search_returns_at_most_k_within_grade`.
  - **`test_real_data.py`:**
    - `test_standards_file_loads`: skipped if `settings.standards_file` doesn't exist. Otherwise it has at least one row, codes are unique, and every grade label parses.
    - `test_labels_exist_in_standards_at_grade`: skipped if either file is missing. Every label code for `settings.classroom` is in the normalized rows, and its band contains the student's grade.
- [ ] **Step 5: Run** `$PY -m pytest agentic/tests/standards agentic/tests/test_real_data.py -q`. Expected: FAIL (modules missing).
- [ ] **Step 6: Implement** `loader.py`, `repository.py`, `standards/fake.py` and `xlsx_fixture`.
- [ ] **Step 7: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass (`db` tests run, since Postgres is up).
- [ ] **Step 8: Commit**
  ```bash
  git add db agentic
  git commit -m "Add standards_at_grade (V6), standards loader and Postgres repository

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
  ```

---

### Task 6: Strategies: FullListStrategy and RagStrategy with guards

**Files:**
- Create: `agentic/src/agentic/review/prompts.py`, `agentic/src/agentic/review/strategies.py`
- Test: `agentic/tests/review/test_full_list.py`, `agentic/tests/review/test_rag.py`

**Interfaces:**
- Consumes: `ChatModel`, `Embedder`, `StandardRef`, `Observation`, `Dropped`, `word_count` (Task 1); `FakeChatModel`, `FakeEmbedder` (Task 2); `InMemoryStandards` (Task 5, used by the tests only)
- Produces:
  - `StandardsSource` Protocol: `at_grade(grade: int) -> list[StandardRef]` and `search(query_embedding: list[float], grade: int, k: int) -> list[StandardRef]`.
  - `StrategyResult(standards: list[StandardRef], observations: list[Observation], dropped: list[Dropped], llm_calls: int, trace: dict)`.
  - `StandardsStrategy` Protocol: `name: Literal["full","rag"]`, `run(paragraphs: list[str], course_grade: int) -> StrategyResult`.
  - The LLM output schemas (pydantic):
    - `Evidence(paragraph: int, reason: str)`
    - `StandardAssessment(standard_code: str, meets: bool, evidence: list[Evidence])`
    - `AssessmentOut(assessments: list[StandardAssessment])`
    - `IssueOut(paragraph: int, issue: str)`
    - `AnalysisOut(issues: list[IssueOut])`
    - `Judgment(issue_id: int, standard_code: str | None, reason: str | None)`
    - `JudgmentOut(judgments: list[Judgment])`
  - `FullListStrategy(chat: ChatModel, standards: StandardsSource)`, which makes 1 call.
  - `RagStrategy(chat: ChatModel, embedder: Embedder, standards: StandardsSource, k: int = 3, max_issues: int = 8)`:
    - Makes 2 chat calls and 1 embed call (all issues batched, `kind="query"`).
    - Issue ids are 1-based in prompt order.
    - Its `trace` is `{"candidates": {issue_id: [codes]}, "issue_count": n}` and **never** includes issue text.
  - `prompts.py`:
    - `numbered_essay(paragraphs) -> str` (`"¶1 …\n¶2 …"`)
    - `assess_prompt(paragraphs, standards) -> tuple[str, str]`
    - `analyze_prompt(paragraphs, max_issues) -> tuple[str, str]`
    - `judge_prompt(issues: list[IssueOut], candidates: dict[int, list[StandardRef]]) -> tuple[str, str]`
    - System prompts must state:
      - You are reviewing student writing against Missouri standards.
      - Cite paragraph numbers.
      - Reasons are at most 12 words and describe the weakness without quoting the essay.
      - Report only real weaknesses; meeting all standards is valid.
      - (`analyze`) Issues are about writing skill, not topic, at most 25 words each.
      - (`judge`) Choose only from the listed candidate codes, or null.

- [ ] **Step 1: Write failing tests.** Set up 3 fake standards at 9–10 and essays with 3 paragraphs.
  - **`test_full_list.py`:**
    - `test_full_list_weakness_becomes_observations`: one standard `meets=False` with 2 evidence items gives 2 observations; `llm_calls==1`; and every standard in the prompt appears in the user text.
    - `test_full_list_guards`: drops a code not in the set, paragraph 7, a 13-word reason and a blank reason. Each gets a `Dropped(stage="assess", reason=...)` naming the rule, with no reason text copied. A `meets=False` entry with no valid evidence left adds `Dropped(reason="no_valid_evidence")`.
    - `test_full_list_omitted_and_duplicate_standards` (Review Focus 2): if the LLM omits a standard, there's `Dropped(reason="not_assessed:<code>")` and no observation. If it repeats a code, the second entry is ignored with `Dropped(reason="duplicate_assessment:<code>")`.
    - `test_full_list_all_met_gives_no_observations`.
  - **`test_rag.py`:**
    - `test_rag_flow_calls_and_trace`: analyze returns 2 issues, the fake embedder and `InMemoryStandards` pick candidates, and the judge maps issue 1 to a candidate and issue 2 to null. Expect 1 observation, `llm_calls==2`, `trace["candidates"]` keys `{1,2}`, and `json.dumps(trace)` doesn't contain either issue text.
    - `test_rag_guards`: drops a judge code not among that issue's candidates, an unknown issue_id and a bad paragraph; more than 8 issues get truncated, with `Dropped(reason="too_many_issues")`.
    - `test_rag_no_issues_skips_judge`: `llm_calls==1`, and no observations.
- [ ] **Step 2: Run** `$PY -m pytest agentic/tests/review -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `prompts.py` and `strategies.py`.
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass, including the import rule.
- [ ] **Step 5: Commit** with `Add FullList and RAG strategies with guards` plus the trailer.

---

### Task 7: Aggregate and the Jev verify step

**Files:**
- Create: `agentic/src/agentic/review/verify.py`
- Modify: `agentic/src/agentic/review/nodes.py` (add `aggregate`)
- Test: `agentic/tests/review/test_aggregate.py`, `agentic/tests/review/test_verify.py`

**Interfaces:**
- Consumes: the models (Task 1); `DecisionModel`, `NoulQuestion`, `NoulResult`, `FakeDecisionModel` (Tasks 1, 3)
- Produces:
  - `nodes.aggregate(observations: list[Observation], standards: list[StandardRef]) -> tuple[list[Finding], list[MetStandard]]`:
    - One `Finding` per code, in standard order. It has sorted unique `paragraphs` and `reasons` in observation order.
    - `summary = f"{concept}: weakness noted in {', '.join('¶'+str(p) for p in paragraphs)}."`. If that's over 40 words, it uses the code in place of the concept.
    - `met` = standards with no finding, in standard order.
  - `verify.build_request(paragraphs, grade, standards, findings, met) -> tuple[dict, dict[str, NoulQuestion]]`:
    - The state is exactly the spec §5.7 shape (paragraph keys are `"1"`, `"2"`, …).
    - Each question's instructions are an object with a `question` field, and refer to state fields by name in backticks.
    - The criteria `true`/`false` texts are taken from spec §5.7.
  - `verify.verify(paragraphs, grade, standards, findings, met, decision: DecisionModel | None, miss_threshold: float) -> tuple[list[Finding], list[MetStandard], Verification]`:
    - `decision is None` → `disabled`.
    - Any exception → `unavailable`, and the inputs are returned unchanged.
    - When it succeeds, it sets `p_correct` / `p_met` from the probabilities, if the key is present and the value is in [0, 1]; otherwise the value stays None.
    - `possible_miss = p_met is not None and p_met < miss_threshold`.
    - Status `ok`, with `model` and `input_tokens` from the `NoulResult`.
    - It never changes the number or order of the findings.
    - It skips the request (status `ok`, nothing to verify) when there are no findings and no met standards.

- [ ] **Step 1: Write failing tests**
  - `test_aggregate_groups_and_template_summary`.
  - `test_aggregate_met_standards_are_the_rest`.
  - `test_summary_within_40_words`.
  - `test_build_request_shape_and_keys`: keys `finding:<code>` and `met:<code>`, and the state has `grade`, `paragraphs`, `standards` and `findings`.
  - `test_verify_sets_probabilities_and_possible_miss`: with threshold 0.5, `p_met` 0.3 gives `possible_miss=True` and 0.7 gives False.
  - `test_verify_disabled_when_no_model`.
  - `test_verify_unavailable_on_error_keeps_review`: a fake raises `DecisionError`; findings are unchanged and `status=="unavailable"`.
  - `test_verify_partial_or_invalid_answers` (Review Focus 4): one key missing and one value 1.7 → both None; the others are set; status `ok`.
- [ ] **Step 2: Run** `$PY -m pytest agentic/tests/review -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with `Add aggregate and Jev verify step (finding + missed-weakness checks)` plus the trailer.

---

### Task 8: The LangGraph workflow

**Files:**
- Create: `agentic/src/agentic/review/state.py`, `agentic/src/agentic/review/graph.py`
- Modify: `agentic/src/agentic/review/nodes.py` (add node functions)
- Test: `agentic/tests/review/test_graph.py`

**Interfaces:**
- Consumes: `LMSClient` (Task 1), `html_to_paragraphs` (Task 4), `StandardsStrategy` (Task 6), `aggregate`, `verify` (Task 7)
- Produces:
  - `state.ReviewState` (TypedDict):
    - `submission_ref`, `course_grade`, `paragraphs`, `strategy`, `standards`, `observations`, `findings`, `met_standards`, `verification`, `llm_calls`, `trace`
    - `dropped: Annotated[list[Dropped], operator.add]`
    - `timings: Annotated[dict[str, float], merge_dicts]`
  - `graph.build_graph(lms: LMSClient, strategy: StandardsStrategy, decision: DecisionModel | None, miss_threshold: float)` returns a compiled LangGraph.
    - The nodes are `fetch`, `number_paragraphs`, `select_and_assess`, `aggregate` and `verify`, in a straight line.
    - Each node records its own elapsed seconds into `timings[node]`.
  - `graph.Reviewer(graph, strategy_name)`:
    - `run(ref: SubmissionRef) -> ReviewResult`.
    - `stream(ref: SubmissionRef) -> Iterator[tuple[str, float]]` yields `(node_name, seconds)` as each node finishes. The final result is then available as `.last_result`.
  - `fetch` sets `course_grade` from `get_course(ref.course_id).grade_level`, and fills `submitted_at` from the submission.

- [ ] **Step 1: Write failing tests** (all fakes: a `FileLMSClient` on fixtures, `FullListStrategy` with `FakeChatModel`, `FakeDecisionModel`):
  - `test_graph_end_to_end_full`: the result has findings with `p_correct` set, `verification.status=="ok"`, the timings keys are all five nodes, and `strategy=="full"`.
  - `test_graph_end_to_end_rag`: with `RagStrategy`, `llm_calls==2`, and `trace` has candidates.
  - `test_stream_yields_nodes_in_order`.
  - `test_result_contains_no_essay_text`: `result.model_dump_json()` doesn't contain any paragraph from the fixture essay.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with `Add LangGraph review workflow and Reviewer` plus the trailer.

---

### Task 9: Wiring and report writer

**Files:**
- Create: `agentic/src/agentic/wiring.py`, `agentic/src/agentic/reports.py`
- Test: `agentic/tests/test_wiring.py`, `agentic/tests/test_reports.py`

**Interfaces:**
- Consumes: everything above
- Produces:
  - `wiring.build_chat(s: Settings) -> ChatModel`, `build_embedder(s) -> Embedder` and `build_decision(s) -> DecisionModel | None`:
    - None when `not s.verify`.
    - `FakeDecisionModel(lambda k: 0.8 if k.startswith("finding:") else 0.6)` when `s.fake_llm` or `decision_provider=="fake"`.
  - `build_lms(s, version: str | None = None) -> LMSClient`.
  - `connect(s, autocommit: bool = True)`: returns a psycopg connection to `database_url_local`, with `register_vector` applied. The CLI uses this instead of importing `psycopg`.
  - `build_standards_source(s, conn=None) -> StandardsSource`:
    - Without fake mode, it's `PostgresStandards(conn or connect(s))`.
    - In fake mode, it's `InMemoryStandards(demo_standards(), FakeEmbedder())`.
  - `build_strategy(s, name: str | None = None) -> StandardsStrategy`.
  - `build_reviewer(s, strategy: str | None = None, version: str | None = None) -> Reviewer`.
  - `build_results_writer(s) -> ResultsWriter`, added in Task 11.
  - `wiring.demo_fake_chat()` (in `wiring.py`, so that `llm/` never imports `review/`): a `FakeChatModel` that, for any essay, marks the first and third standards it's given as not met, citing ¶2 with fixed short reasons. For RAG it returns 2 issues and judges the first.
  - `reports.write_review_report(result: ReviewResult, reports_dir: Path, now: datetime | None = None) -> Path`. Writes `<submission_id>-<strategy>-<YYYYmmddTHHMMSS>.json` containing `result.model_dump(mode="json")` plus `models: {chat, embedder, decision}`.
  - `reports.print_summary(result) -> str`: human-readable findings with P(correct) and possible misses.

- [ ] **Step 1: Write failing tests**
  - `test_fake_mode_builds_runnable_reviewer`: with `FAKE_LLM=1` and fixture data in `tmp_path`, `build_reviewer(...).run(ref)` returns findings with `p_correct==0.8`.
  - `test_verify_off_gives_disabled`.
  - `test_strategy_override`.
  - `test_report_has_no_essay_or_issue_text`: write a report from a RAG fake run, read the file, and assert no paragraph text appears.
  - `test_print_summary_lists_possible_misses`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with `Add wiring and review report writer` plus the trailer.

---

### Task 10: CLI: `review` and `load-standards`

**Files:**
- Create: `agentic/src/agentic/__main__.py`
- Test: `agentic/tests/test_cli.py`

**Interfaces:**
- Consumes: `wiring` (including `wiring.connect`), `reports`, `dataset.resolve_student`, `standards.loader` and `results.seed` (allowed: lab utilities, not Adapters; the CLI never imports `psycopg` itself)
- Produces: `main(argv: list[str] | None = None) -> int`, with argparse subcommands:
  - `review <student> [--classroom V] [--strategy full|rag] [--no-verify] [--persist]`:
    - Prints `print_summary`, writes the report and returns 0.
    - For an unknown or ambiguous student, it prints the `LookupError` message to stderr and returns 2.
    - With `--persist`, it calls `build_results_writer(s).save(result)` and prints `saved (review_run <id>)` or `already reviewed (review_run <id>); nothing written`.
  - `load-standards [--file PATH]`:
    - Prints `LoadReport` and returns 0.
    - For a missing file, it prints `standards file not found: <path>` and returns 2.
  - The `generate-essays`, `evaluate` and `seed-demo` subcommands are added by Tasks 11–13.

- [ ] **Step 1: Write failing tests** (FAKE_LLM=1, fixture data via monkeypatched env `DATA_DIR`/`REPORTS_DIR`). Add `DATA_DIR`/`REPORTS_DIR`/`CLASSROOM` support to `Settings.load` if it's not already there.
  - `test_review_prints_findings_and_writes_report`.
  - `test_review_unknown_or_ambiguous_student` (Review Focus 1): exit 2, the message is on stderr, and the captured output has no `Traceback`.
  - `test_load_standards_missing_file`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass, including the import rule on `__main__.py`.
- [ ] **Step 5: Commit** with `Add CLI review and load-standards` plus the trailer.

---

### Task 11: Persistence: seed-demo and PostgresResultsWriter

**Files:**
- Create: `agentic/src/agentic/results/seed.py`, `agentic/src/agentic/results/postgres_writer.py`
- Modify:
  - `agentic/src/agentic/wiring.py` (`build_results_writer`)
  - `agentic/src/agentic/__main__.py` (`seed-demo`, `--persist`)
- Test: `agentic/tests/results/test_postgres_writer.py` (`db`), `agentic/tests/test_cli.py` (persist message)

**Interfaces:**
- Consumes: `ReviewResult`, `SaveOutcome`, `ResultsWriter` (Task 1); `dataset` (Task 4); the standards loaded in the DB (Task 5)
- Produces:
  - `seed.seed_demo(conn, data_dir, version) -> int`. Upserts:
    - `teacher('demo-teacher', name 'Demo Teacher')`
    - `classroom(id=course_id(v), lms_course_id=course_id(v), teacher_id 'demo-teacher', subject 'ela', grade_level=classroom_grade, name f"Classroom {v}")`
    - One `student(id=hash, lms_user_id=hash)` per student
    - `assignment(id=assignment_id(v), lms_assignment_id=assignment_id(v), classroom_id, title 'Essay 1', submission_type 'essay')`

    It returns the student count. Safe to rerun.
  - `PostgresResultsWriter(conn)` implements `ResultsWriter`, inside `with conn.transaction()` blocks only:
    1. If `submission (lms_submission_id=ref.submission_id, attempt)` exists with `review_status='succeeded'`, return `SaveOutcome("duplicate", existing review_run_id)` with no writes. (Ruling: the duplicate check comes before inserting a run, so no empty runs are created.)
    2. Insert a `review_run` (`submission_review`, `manual`, `running`, `started_at=now()`, `submission_count=1`).
    3. In one transaction:
       - Claim: insert the submission, or update a `failed` / stale `in_progress` row (run not `running`, or started over 1 hour ago) to `in_progress` with the new run id.
       - Insert observations (`chunk_index=paragraph-1`, level `paragraph`, `standard_id` looked up by code).
       - Insert findings (`summary`, `observation_count`).
       - Insert `finding_observation` and `finding_standard`.
       - Set the submission to `succeeded`, `reviewed_at=now()`, `chunker_version='mvp-whole-essay-1'`.
       - Set the run to `succeeded`, `completed_count=1`, `finished_at=now()`.
    4. On an exception in step 3, mark the run `failed`, with `error` = the exception type name (no message), and re-raise.
  - `wiring.build_results_writer(s) -> ResultsWriter` uses a new autocommit connection.

- [ ] **Step 1: Write failing `db` tests** (using the `db_conn` fixture, which rolls back; standards are loaded with `FakeEmbedder` from an `xlsx_fixture` containing the result's codes):
  - `test_seed_demo_idempotent`.
  - `test_save_writes_expected_rows`: 1 run, a submission `succeeded`, N observations with `chunk_index` = paragraph−1, findings with links, and no column in any written row contains essay text.
  - `test_save_duplicate_attempt` (Review Focus 5): the second save returns `duplicate` with the same run id, and the row counts are unchanged.
  - `test_failed_save_leaves_no_observations`: a result containing an unknown standard code makes the run `failed`, leaves 0 observations, and sets the submission to not `succeeded`.
  - `test_cli_persist_duplicate_message` (in `test_cli.py`, `db`): run twice; the second prints `already reviewed` and exits 0.
- [ ] **Step 2: Run** `$PY -m pytest agentic/tests/results -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with `Add seed-demo and PostgresResultsWriter (claim-persist protocol)` plus the trailer.

---

### Task 12: Essay generator

**Files:**
- Create: `agentic/src/agentic/synth/__init__.py`, `agentic/src/agentic/synth/assignment.py`, `agentic/src/agentic/synth/generate_essays.py`
- Modify: `agentic/src/agentic/__main__.py` (`generate-essays [--classroom V] [--overwrite]`)
- Test: `agentic/tests/synth/test_generate.py`

**Interfaces:**
- Consumes: `ChatModel`, `FakeChatModel`, `dataset` (Tasks 1, 2, 4)
- Produces:
  - `assignment.ASSIGNMENT_PROMPT: str`: one argumentative-essay prompt, about five paragraphs, on a school-appropriate topic.
  - `EssayOut(paragraphs: list[str])`, with at least 3 items.
  - `build_prompt(row: LabelRow) -> tuple[str, str]`. The system and user text must:
    - Write as a grade-`row.grade` student.
    - For each underdeveloped item, include its concept and description and the severity wording (Approaching = occasional, Developing = frequent, Beginning = pervasive).
    - Be otherwise proficient.
    - Never name standards or label flaws.
    - When `meets_all_standards`, ask for a clean, proficient essay.
  - `generate(chat: ChatModel, labels: list[LabelRow], out_path: Path, version: str, overwrite: bool = False) -> GenerateReport(written: int, skipped: int)`:
    - Appends one `EssayRow` per student (`submission_id=f"sub-{hash[:12]}"`, `attempt=1`, `submitted_at=2026-10-01T15:00:00Z`, `course_id`/`assignment_id` from `dataset`).
    - Without `--overwrite`, it skips hashes already in the file.
    - With it, it rewrites the file.
- [ ] **Step 1: Write failing tests**
  - `test_prompt_includes_concepts_and_severity_not_codes`: the codes don't appear; the concepts and `"frequent"` do.
  - `test_prompt_clean_essay_when_meets_all`.
  - `test_generate_writes_rows_and_skips_existing`.
  - `test_generate_overwrite`.
  - `test_cli_generate_essays_fake`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with `Add synthetic essay generator` plus the trailer.

---

### Task 13: Evaluation with calibration

**Files:**
- Create: `agentic/src/agentic/eval.py`
- Modify: `agentic/src/agentic/__main__.py` (`evaluate [--classroom V] [--strategy full|rag|both] [--students N]`)
- Test: `agentic/tests/test_eval.py`

**Interfaces:**
- Consumes: `ReviewResult`, `LabelRow`, `Reviewer`, `wiring`, `reports`
- Produces:
  - `concept_of(code: str) -> str` (the first 4 dot-separated parts).
  - `Counts(tp: int, fp: int, fn: int)`, with `.precision` and `.recall` (0.0 when the denominator is 0).
  - `score(found: set[str], expected: set[str], level: Literal["exact","concept"]) -> Counts`.
  - `split_labels(row: LabelRow, allowed_codes: set[str]) -> tuple[set[str], list[str]]` returns the in-scope expected codes and the out-of-scope codes.
  - `brier(pairs: list[tuple[float, bool]]) -> float`.
  - `reliability(pairs, bins: int = 5) -> list[Bin(lo: float, hi: float, count: int, mean_p: float, frac_true: float)]`.
  - `threshold_table(per_student: list[tuple[list[Finding], set[str]]], cutoffs=(0.3, 0.5, 0.7)) -> list[ThresholdRow(cutoff, precision, recall)]`, at the concept level. For each cutoff, findings with `p_correct < cutoff` are hidden; findings with `p_correct=None` are always kept.
  - `miss_recall(per_student: list[tuple[ReviewResult, set[str]]]) -> float | None`: of the expected codes not found, the fraction flagged `possible_miss`.
  - `run_evaluation(reviewers: dict[str, Reviewer], labels: list[LabelRow], essays: list[EssayRow], allowed_codes: set[str], students: int | None = None) -> EvalReport`:
    - Per strategy: exact and concept `Counts`, the false-alarm rate (findings per student among `meets_all_standards`), LLM calls, seconds, Brier score and reliability for both checks, the threshold table, miss recall, and per-student rows.
    - It lists out-of-scope labels.
  - `format_report(report) -> str`, with the strategies side by side.
  - The CLI writes `eval-<timestamp>.json` to `reports_dir` and prints `format_report`.
  - The finding-check truth is `concept_of(code) in {concept_of(e) for e in expected}`; the met-check truth is `code not in expected`.

- [ ] **Step 1: Write failing tests** (hand-made `ReviewResult`s, no graph needed except the last test):
  - `test_concept_of`.
  - `test_score_exact_and_concept`: found `{"9-10.W.3.A.d"}`, expected `{"9-10.W.3.A.a"}` gives exact tp 0, concept tp 1.
  - `test_split_labels_out_of_scope`.
  - `test_brier_known_values`: `[(1.0,True),(0.0,False)]`→0.0, and `[(0.5,True)]`→0.25.
  - `test_reliability_bins`.
  - `test_threshold_table`.
  - `test_miss_recall`.
  - `test_run_evaluation_both_strategies_fake`: FAKE_LLM=1 with fixtures, both strategies present in the report.
  - `test_students_limit`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass.
- [ ] **Step 5: Commit** with `Add evaluation: precision/recall, strategy comparison, Jev calibration` plus the trailer.

---

### Task 14: Streamlit demo

**Files:**
- Create: `agentic/src/agentic/demo_view.py`, `agentic/demo/app.py`
- Test: `agentic/tests/test_demo_view.py`, `agentic/tests/test_demo_app.py`

**Interfaces:**
- Consumes: `wiring.build_reviewer`, `build_lms`, `dataset.load_labels`/`load_essays`, `html_to_paragraphs`, `eval.concept_of`
- Produces:
  - `demo_view.Comparison(hits: list[str], misses: list[str], extras: list[str])`.
  - `demo_view.compare(found_codes: set[str], expected_codes: set[str]) -> Comparison`, at the concept level.
  - `demo_view.student_options(labels) -> list[tuple[str, str]]` gives `(hash, f"{hash[:8]} · {'meets all' if meets else 'has weaknesses'}")`.
  - `app.py` follows the spec §11 layout:
    - The header has a picker, a strategy radio (`Full list`/`RAG`) and a `Run review` button.
    - The left column shows ¶-numbered paragraphs.
    - The right column shows findings with `P(correct)` and a "Possible missed weaknesses" list, or "Verification unavailable".
    - The bottom has the comparison strip and an `st.expander("Steps")` holding the streamed `(node, seconds)` rows and, for RAG, the candidate codes for each issue.
    - The footer has the scope note.
    - The labels are read only after the run, for the strip.
- [ ] **Step 1: Write failing tests**
  - `test_compare_concept_level`.
  - `test_student_options_labels`.
  - `test_demo_app_runs_in_fake_mode`: `AppTest.from_file("agentic/demo/app.py")`, with env FAKE_LLM=1 and fixture data. Run, select the first student, click the button and run again; assert there's no exception and the page markdown contains `P(correct)`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$PY -m pytest agentic/tests -q`. Expected: all pass, including the import rule on `demo/app.py`.
- [ ] **Step 5: Manual check:** run `FAKE_LLM=1 agentic/.venv/Scripts/streamlit run agentic/demo/app.py`, open the page, run a review in both strategies and confirm the layout. Stop the server.
- [ ] **Step 6: Commit** with `Add Streamlit demo harness` plus the trailer.

---

### Task 15: Live smoke tests and run documentation

**Files:**
- Create: `agentic/tests/test_live.py`
- Modify: `CLAUDE.md` (Repo status section: agentic setup and commands), `agentic/README.md` (setup, commands, fake mode)

**Interfaces:**
- Consumes: everything

- [ ] **Step 1: Write the live tests** (marked `live`; each skips when its key is empty):
  - `test_live_gemini_full_review`: real `GeminiChatModel` + `FullListStrategy` on one fixture essay; the result validates and every finding code is in the allowed set.
  - `test_live_gemini_embed_dim`: 768 floats.
  - `test_live_jev_noul`: one question built by `verify.build_request` on a fixture; every probability is in [0, 1].
- [ ] **Step 2: Run** `$PY -m pytest agentic/tests -q -m live`. Expected: Jev passes (the key is set). The Gemini tests pass if `LLM_API_KEY` is set, otherwise they show as skipped. Record what ran.
- [ ] **Step 3: Update docs:**
  - `agentic/README.md`: the venv setup, every CLI command, `FAKE_LLM=1`, and how to run the `db`/`live` tests.
  - `CLAUDE.md` "Repo status": add those commands in short form, with PowerShell equivalents for `<` redirection.
- [ ] **Step 4: Run the full suite** `$PY -m pytest agentic/tests -q` plus the SQL suite. Expected: all pass.
- [ ] **Step 5: Commit** with `Add live smoke tests and agentic run docs` plus the trailer.
