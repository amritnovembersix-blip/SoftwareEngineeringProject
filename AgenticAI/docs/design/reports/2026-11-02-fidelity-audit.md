# Cross-model fidelity audit

## How to read this

The audit re-runs generate-course's checker prompt with a different model on a stratified sample and compares its verdicts with the original checker's. It is a second opinion, not ground truth: where the two disagree, either may be wrong. The dataset is not changed. Only codes, family names, ids and counts appear here.

## Run

- Audit model: gemini-4-argon; writer model (original checker): gemini-3.8-flash
- Sampled: 40 of 583 written submissions; usable replies: 40 (unusable: 0)
- Calls: 40; wall time: 43.6 s
- Possibly unjudged original rows: 0 (every expected check missing and no extra; generate-course also writes this when its last checker reply was malformed, so these may not be real verdicts). Agreement is shown with them and, further down, without them.
- Tokens: about 40352 in, 6000 out. This is an estimate from prompt size (the ChatModel Adapter exposes no token usage); multiply by your model's prices for a cost estimate.

## Coverage

| dimension | value | population | sampled | required |
|---|---|---:|---:|---|
| arm | control | 288 | 17 | yes |
| arm | intervention | 295 | 23 | yes |
| band | Approaching | 106 | 8 | yes |
| band | Beginning | 195 | 12 | yes |
| band | Developing | 186 | 15 | yes |
| band | on-track | 96 | 5 | yes |
| kind | intervention | 7 | 3 | yes |
| kind | regular | 576 | 37 |  |
| module | ri | 327 | 26 | yes |
| module | rl | 256 | 14 | yes |
| original | fail | 34 | 3 | yes |
| original | pass | 549 | 37 |  |
| profile | Fluent writer, shallow analysis | 99 | 5 | yes |
| profile | Foundational gaps | 96 | 4 | yes |
| profile | On track | 128 | 7 | yes |
| profile | Regressing | 64 | 7 | yes |
| profile | Strong reader, weak conventions | 132 | 13 | yes |
| profile | Vocabulary | 64 | 4 | yes |
| quirk | no | 224 | 14 |  |
| quirk | yes | 359 | 26 | yes |
| type | essay | 72 | 7 | yes |
| type | paragraph | 328 | 20 | yes |
| type | short_answer | 183 | 13 | yes |

## Agreement per check (original checker vs audit)

| check | n | both present | both absent | original only | audit only | agreement | kappa |
|---|---:|---:|---:|---:|---:|---:|---:|
| agreement | 11 | 11 | 0 | 0 | 0 | 100% | n/a |
| evidence | 14 | 14 | 0 | 0 | 0 | 100% | n/a |
| mechanics | 4 | 4 | 0 | 0 | 0 | 100% | n/a |
| organization | 9 | 7 | 1 | 0 | 1 | 89% | 0.61 |
| quirk:3.L.1.A.d | 2 | 2 | 0 | 0 | 0 | 100% | n/a |
| quirk:3.W.1.B.d | 4 | 4 | 0 | 0 | 0 | 100% | n/a |
| quirk:3.W.2.A.a | 4 | 4 | 0 | 0 | 0 | 100% | n/a |
| quirk:3.W.3.A.g | 1 | 1 | 0 | 0 | 0 | 100% | n/a |
| quirk:4.W.1.A.c | 2 | 2 | 0 | 0 | 0 | 100% | n/a |
| quirk:4.W.3.A.c | 4 | 4 | 0 | 0 | 0 | 100% | n/a |
| quirk:5.L.1.A.e | 2 | 1 | 0 | 0 | 1 | 50% | 0.00 |
| quirk:5.W.2.B.a | 1 | 1 | 0 | 0 | 0 | 100% | n/a |
| quirk:8.W.2.A.a | 2 | 2 | 0 | 0 | 0 | 100% | n/a |
| quirk:8.W.2.A.b | 1 | 1 | 0 | 0 | 0 | 100% | n/a |
| quirk:8.W.2.A.c | 3 | 3 | 0 | 0 | 0 | 100% | n/a |
| sentence_boundaries | 15 | 15 | 0 | 0 | 0 | 100% | n/a |
| theme_central_idea | 3 | 3 | 0 | 0 | 0 | 100% | n/a |
| vocabulary | 4 | 4 | 0 | 0 | 0 | 100% | n/a |

### Totals

| check | n | both present | both absent | original only | audit only | agreement | kappa |
|---|---:|---:|---:|---:|---:|---:|---:|
| family | 60 | 58 | 1 | 0 | 1 | 98% | 0.66 |
| quirk | 26 | 25 | 0 | 0 | 1 | 96% | 0.00 |
| all | 86 | 83 | 1 | 0 | 2 | 98% | 0.49 |

## Agreement per most-severe band

| band | checks n | check agreement | check kappa | submissions n | pass agreement |
|---|---:|---:|---:|---:|---:|
| on-track | 0 | n/a | n/a | 5 | 100% |
| Approaching | 12 | 100% | n/a | 8 | 100% |
| Developing | 38 | 97% | 0.00 | 15 | 93% |
| Beginning | 36 | 97% | 0.65 | 12 | 92% |

## Pass/fail per submission (same predicate as generate-course)

- Both pass: 37; both fail: 1; original pass, audit fail: 0; original fail, audit pass: 2
- Agreement: 95%; kappa: 0.48

## Extras (unplanned severe weaknesses the audit lists)

- Submissions with any extra code: 0
- (none)

## Without the possibly unjudged rows

Excludes 0 submissions whose original row may be a malformed check.

| check | n | both present | both absent | original only | audit only | agreement | kappa |
|---|---:|---:|---:|---:|---:|---:|---:|
| agreement | 11 | 11 | 0 | 0 | 0 | 100% | n/a |
| evidence | 14 | 14 | 0 | 0 | 0 | 100% | n/a |
| mechanics | 4 | 4 | 0 | 0 | 0 | 100% | n/a |
| organization | 9 | 7 | 1 | 0 | 1 | 89% | 0.61 |
| quirk:3.L.1.A.d | 2 | 2 | 0 | 0 | 0 | 100% | n/a |
| quirk:3.W.1.B.d | 4 | 4 | 0 | 0 | 0 | 100% | n/a |
| quirk:3.W.2.A.a | 4 | 4 | 0 | 0 | 0 | 100% | n/a |
| quirk:3.W.3.A.g | 1 | 1 | 0 | 0 | 0 | 100% | n/a |
| quirk:4.W.1.A.c | 2 | 2 | 0 | 0 | 0 | 100% | n/a |
| quirk:4.W.3.A.c | 4 | 4 | 0 | 0 | 0 | 100% | n/a |
| quirk:5.L.1.A.e | 2 | 1 | 0 | 0 | 1 | 50% | 0.00 |
| quirk:5.W.2.B.a | 1 | 1 | 0 | 0 | 0 | 100% | n/a |
| quirk:8.W.2.A.a | 2 | 2 | 0 | 0 | 0 | 100% | n/a |
| quirk:8.W.2.A.b | 1 | 1 | 0 | 0 | 0 | 100% | n/a |
| quirk:8.W.2.A.c | 3 | 3 | 0 | 0 | 0 | 100% | n/a |
| sentence_boundaries | 15 | 15 | 0 | 0 | 0 | 100% | n/a |
| theme_central_idea | 3 | 3 | 0 | 0 | 0 | 100% | n/a |
| vocabulary | 4 | 4 | 0 | 0 | 0 | 100% | n/a |

### Totals

| check | n | both present | both absent | original only | audit only | agreement | kappa |
|---|---:|---:|---:|---:|---:|---:|---:|
| family | 60 | 58 | 1 | 0 | 1 | 98% | 0.66 |
| quirk | 26 | 25 | 0 | 0 | 1 | 96% | 0.00 |
| all | 86 | 83 | 1 | 0 | 2 | 98% | 0.49 |

- Pass/fail: both pass 37; both fail 1; original pass, audit fail 0; original fail, audit pass 2; agreement 95%; kappa 0.48
