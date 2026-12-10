# Langfuse tracing for review runs (design)

Date: 2026-11-29. Owner: Justin. Size: small change.

## Intent

Trace every review run in the local Langfuse instance (already running in Docker at `http://localhost:3000`)
so the reviewers can be debugged and tuned: per run, see each graph stage and each model call with its full
prompt, response, tokens, latency and prompt version.

## Goals

- One Langfuse trace per review (one `SubmissionRef`), for both the v2 and MVP pipelines.
- Graph nodes (planner, band reviewers, critic, arbiter, ...) appear as nested spans.
- Every `ChatModel` call appears as a generation inside the node that made it: system + user prompt,
  structured response, model label (`model_label()`), token `Usage`, latency, and prompt version when known.
- Trace metadata to filter on: course/classroom, assignment, student hash, pipeline, profile, `settings_hash`,
  `tuning_hash`. Session id = the CLI/eval/sweep run, so one `evaluate --repeat K` groups together.

## Non-goals

- No cost dashboards, Langfuse prompt management, datasets or Langfuse evals (we keep our own eval harness).
- No change to `ReviewResult.trace`, persistence, or the review workflow's behavior.
- No tracing of embeddings or the Jev decision model in this pass (easy to add later with the same wrapper).

## Anti-goals

- Tracing must never break or slow a review: if Langfuse is down or unset, reviews run exactly as today.
- No hard dependency: production installs without `langfuse`.
- Never point it at real student data (see Constraints).

## Constraints

- **Privacy exception:** CLAUDE.md forbids submission text in traces. Tracing is a dev/tuning tool used only
  with synthetic data, so full text is allowed there. Add that exception to CLAUDE.md's data-privacy section in
  the same change. Off by default.
- Adapter boundary stays: the workflow only sees `ChatModel`. Tracing is a GoF **Decorator** over `ChatModel`.
- Production must not import the lab (`test_import_rule.py`); all tracing code lives in `agentic/`.
- Secrets in `.env`; add blank `LANGFUSE_*` entries to `.env.example`.

## Approaches

- **A. LangGraph callback + `TracingChatModel` decorator (picked).** Nested trace: review → node → generation.
  Best for tuning. Risk: generations from parallel band reviewers (`Send`) must land under the right node span;
  the builder must confirm the OpenTelemetry context propagates through LangGraph's worker threads.
- B. Decorator only, one root span per review. Simpler, but calls are flat; you can't tell which stage made
  which call.
- C. Upload `ReviewResult.trace` after the run. Cheapest, but no prompts/responses, so useless for tuning.

## Decided

- Enabled when `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_HOST` are set (plus an explicit
  `LANGFUSE_ENABLED=0` kill switch). Read through `Settings`, like every other knob.
- `langfuse` is an optional extra: `pip install -e "agentic[trace]"`. Missing package + keys set → one warning,
  tracing off.
- `build_chat` wraps whatever it builds (Gemini or fake) in `TracingChatModel` when tracing is on. The wrapper
  forwards `model_name`, `reasoning` and any other attributes the code reads, so provenance is unchanged.
- Node spans come from the graphs' own `_timed` wrapper (and the v2 `band` node), via
  `start_as_current_span`; both reviewers' `stream()` open the root `review` trace with the metadata above and
  the session id. (Changed in planning from Langfuse's LangGraph `CallbackHandler`: in SDK v3 its node spans are
  never the *current* OpenTelemetry context, so model calls recorded by `TracingChatModel` would attach to the
  root instead of the node that made them.)
- Flush Langfuse at the end of each CLI command and eval run so short runs aren't lost (the service relies on the
  client's background flush and its exit hook).
- Works with `FAKE_LLM=1` so the wiring can be checked with no API key.

## Left to the builder

- Langfuse SDK version (v3, OTel-based, is current) and the exact API for generations and the callback handler.
- How to pass the session id and trace metadata down (a small context helper is fine).
- Tests: wrapper forwards calls and attributes; tracing off when unset; review still succeeds when Langfuse
  raises. One manual check against the local instance with `FAKE_LLM=1` and then a real model.
- A short "Tracing" section in `agentic/README.md`.
