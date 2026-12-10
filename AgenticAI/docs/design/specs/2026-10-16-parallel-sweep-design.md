# Parallel class review (sweep concurrency)

Status: DRAFT · 2026-10-16

## Problem

A class review (`POST /sweeps`) reviews essays one after another. Each essay is one Gemini call plus
one Jev call, so a 20-essay class takes 20 × (call time), several minutes with the real model. The
demo recording should stay under 5 minutes, and the Review class button is its centerpiece.

The model is not the bottleneck to fix: our own throttle (`LLM_RPM=10`, the free tier) and the
one-at-a-time loop are. A paid tier allows far more calls per minute.

## Design

- **`REVIEW_CONCURRENCY`** (new setting, default `1`): how many essays a sweep reviews at once. The
  default keeps today's behavior exactly.
- **Thread pool in the sweep:** up to `REVIEW_CONCURRENCY` reviews run in parallel worker threads.
- **One reviewer and one database connection per worker thread.** A psycopg connection carries one
  transaction at a time, and `Reviewer` keeps per-run state, so neither is shared between threads.
  Connections are closed when the sweep ends.
- **Exact progress:** completed, skipped and failed counts are updated under a lock after each essay,
  so `GET /runs/{id}` (the "12 of 20" line) stays correct.
- **One shared rate limit:** every Gemini client for the same model and `LLM_RPM` shares one
  `RateLimiter` (created in `wiring.py`), and the limiter is thread-safe. `LLM_RPM` stays the real
  ceiling for the whole process, however many workers run.
- **Unchanged:** one review per essay attempt, skip-if-reviewed, a failure doesn't stop the others,
  content-free errors, the API contract.

## Configuration for the demo

| Setting | Free tier | Paid tier (demo) |
|---|---|---|
| `REVIEW_CONCURRENCY` | `1` | `5` |
| `LLM_RPM` | `10` | `60` |

Expected: roughly 5× faster, so a 20-essay class finishes in about a minute. To be confirmed by a
timed run with the real model.

## Risks

- **Jev has no client-side rate limit.** With 5 workers it receives up to 5 calls at once. It retries
  on "slow down" responses; a strict Jev limit would show up in the timed run.
- **Database down at the start:** each worker fails separately, so the run reports "N of N reviews
  failed" instead of one failure.

## Out of scope

Lower Gemini thinking level, a different model, parallel reviews for the single-essay webhook.
