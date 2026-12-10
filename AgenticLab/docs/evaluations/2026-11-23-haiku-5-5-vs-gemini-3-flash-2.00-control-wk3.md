<!-- Runs 2026-11-23: evaluate --course 2.00-control --through-week 3 --students 6 --profile supervised, LLM_PROVIDER=anthropic LLM_MODEL=claude-haiku-5-5, by stage against Gemini's run A flag log flags-20261122T200339.jsonl (A: evalv2-20261123T143241, B: evalv2-20261123T150259), plus week 1 --repeat 2 for agreement (C: evalv2-20261123T151821). Gemini figures from docs/evaluations/2026-11-22-reviewer-fixes-phase3-baseline-2.00-control-wk3.md. Codes and counts only. -->

# Claude Haiku 5.5 against Gemini 3 Flash Preview on 2.00-control, weeks 1-3

Same code (lab `main` plus the Claude Adapter), answer key, `supervised` profile, reasoning levels and runs as the
2026-11-22 Phase 3 baseline. Only the chat model changed. Embeddings (Gemini) and the decision step (Jev) did not.
Each reviewer's `low` or `high` level is sent to Claude as its effort, with adaptive thinking.

## Headline

| | Gemini 3 Flash Preview (A / B, mean) | Haiku 5.5 (A / B, mean) |
|---|---|---|
| Concept P/R, overall | 0.59/0.57, 0.63/0.54 → **0.61/0.555** | 0.71/0.49, 0.64/0.43 → **0.675/0.46** |
| Exact P/R, overall | 0.42/0.40, 0.44/0.39 → 0.43/0.395 | 0.51/0.32, 0.46/0.27 → 0.485/0.295 |
| Concept P/R, reviewers stage | 0.39/0.65, 0.42/0.62 | 0.61/0.50, 0.53/0.43 |
| Run-to-run spread (concept P/R) | 0.04/0.03 | 0.07/0.06 |
| Agreement (C, week 1, two runs) | 97% | 96% |
| Slots hit | 0 of 12, 0 of 12 | **4 of 12, 4 of 12** |
| Planted codes the critic and arbiter removed | 13, 8 | 1, 2 |
| Chain flags | 22, 20 | 14, 15 |
| Tokens per review (in + out) | 36.2k, 34.4k | 44.5k, 43.0k |
| Cost per run of 36 reviews (chat model only) | ~$2.50, ~$2.34 | **$0.42, $0.40** |
| Wall time per run | 50, 46 min | 33, 30 min |

- **Haiku is more precise and finds less.** Concept precision rose by 0.065 (run A alone reached the 0.70 bar), and
  concept recall fell by about 0.10.
- **Haiku's recall is lost at the reviewers, not after them.** The critic and arbiter removed 1 to 2 planted codes,
  against Gemini's 8 to 13. Gemini's reviewers stage reaches 0.62 to 0.65 concept recall and then loses it. Haiku's
  starts at 0.43 to 0.50.
- **Cost is about a sixth, and each run is about a third faster.** Haiku reads more input tokens, but its prices are
  a fifth (input) and a sixth (output) of Gemini's. Haiku's spend is now counted toward `--max-usd`.
- **Agreement is the same** (96% against 97%). The spread between A and B is about twice Gemini's.
- **Grade 5 language is no better.** Exact recall is 11/38 and 10/38 (Gemini: 11/38, 13/38). The slots that hit
  were grade 5 codes the reviewers now name exactly.

## Why Haiku finds less: replies dropped for format

The reviewers drop a reply that breaks the output rules. Gemini lost no planted code that way. Haiku lost 8 in run A
and 11 in run B ("planted codes with no verdict": `no_support_level` and `no_valid_evidence`). Haiku also often
breaks the 12-word limit on reasons (`reason_too_long`: 32 evidence items dropped in A, 28 in B), and in run A `6+-reading` returned 23
judgments for groups it was not given (`unknown_group`).

So part of the recall gap is about following the format, not about judgment. The 8 to 11 lost planted codes are
roughly the size of the gap. This is likely fixable cheaply, for example by stating the rules more firmly in the
prompt for this model, or by shortening an over-long reason instead of dropping the verdict (the 12-word privacy rule
still holds). Neither has been tried yet.

## Reported, not gated

| | Gemini A | Gemini B | Haiku A | Haiku B |
|---|---|---|---|---|
| Grade 3 / 4 / 5 language, exact recall | 9/12, 8/10, 11/38 | 9/12, 7/10, 13/38 | 8/12, 4/10, 11/38 | 8/12, 3/10, 10/38 |
| `6+-reading` precision / recall | 0.54/0.50 | 0.57/0.46 | 1.00/0.47 | 0.50/0.35 |
| Support-level agreement (exact matches) | 30% (14/46) | 40% (18/45) | 35% (13/37) | 39% (12/31) |
| Exact precision without chain flags | 0.53 | 0.55 | 0.64 | 0.58 |

- **Support levels skew the other way.** Gemini rated planted `approaching` codes `developing`. Haiku rated planted
  `beginning` codes `approaching` (5 and 4 times).

## Next

The choice is between Gemini's recall and Haiku's precision, cost and speed. Haiku's recall gap looks partly
mechanical, so the cheap next step is to fix the format drops for Haiku and run A/B/C again (about $1). The
default stays Gemini until then: switching is `LLM_PROVIDER=anthropic` and `LLM_MODEL=claude-haiku-5-5` in `.env`,
with no code change.
