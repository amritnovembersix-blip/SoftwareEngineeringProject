Evaluation over 20 students
Strands reviewed: W, RL
Out-of-scope labels: 0

| des                               | full |  full-noctx |
|---|---|---|
| exact precision                   |  0.25     |   0.24 |
| exact recall                       | 0.29     |   0.43 |
| concept precision                  | 0.47     |   0.36 |
| concept recall                     | 0.47     |   0.47 |
| false alarms / clean student       | 0.40     |   0.50 |
| miss recall                        | 0.60     |   0.50 |
| recall (Approaching)               | 0.25     |   0.25 |
| recall (Developing)                | 0.22     |   0.33 |
| recall (Beginning)                 | 0.38     |   0.62 |
| not-evident verdicts                |   2     |     21 |
| Brier (finding)                    | 0.285    |   0.364 |
| Brier (met)                        | 0.257   |    0.238 |
| LLM calls                            | 20   |       20 |
| seconds                            | 767.5 |       560.0 |

Thresholds (full): cutoff precision recall
  0.30  0.47  0.47
  0.50  0.47  0.47
  0.70  0.47  0.37
Finding reliability (full): bin count mean_p frac_true
  0.0-0.2  0  0.00  0.00
  0.2-0.4  0  0.00  0.00
  0.4-0.6  0  0.00  0.00
  0.6-0.8  9  0.70  0.44
  0.8-1.0  15  0.88  0.67
Met reliability (full): bin count mean_p frac_true
  0.0-0.2  5  0.17  0.80
  0.2-0.4  33  0.27  0.82
  0.4-0.6  46  0.51  0.93
  0.6-0.8  44  0.68  0.91
  0.8-1.0  6  0.81  1.00
Not evident (full): 9-10.W.3.A.a x1, 9-10.W.3.A.b x1
Per-student (full): 
| student | expected | found | possible misses | LLM calls |
| --- | --- | --- | --- | --- |
|  ae665288 | 9-10.W.3.A.c,9-10.W.3.A.d | 9-10.RL.1.D,9-10.W.3.A.b,9-10.W.3.A.c | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.d | 1 |
|  7bcd1c55 | - | 9-10.RL.1.D | - | 1 |
|  cd09fa43 | - | 9-10.RL.1.A | 9-10.RL.1.D,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  1642ade4 | 9-10.RL.1.A,9-10.RL.1.D,9-10.RL.2.D | 9-10.RL.1.D | 9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  078de1b2 | 9-10.RL.1.D,9-10.W.2.A,9-10.W.3.A.a | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.c,9-10.W.3.A.d | 9-10.RL.1.D,9-10.W.3.A.b | 1 |
|  d84b9109 | - | - | 9-10.RL.1.D | 1 |
|  c3369f37 | - | 9-10.RL.1.D | - | 1 |
|  12fa7d7f | 9-10.W.3.A.a | 9-10.W.2.A,9-10.W.3.A.b | 9-10.RL.1.D,9-10.W.3.A.a,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  fcfa4ddb | - | - | 9-10.RL.1.D | 1 |
|  9b7d8c48 | - | 9-10.RL.1.D | - | 1 |
|  31faee95 | - | - | 9-10.RL.1.D | 1 |
|  62be4d28 | 9-10.RL.1.A,9-10.RL.1.D | 9-10.RL.1.A | 9-10.RL.1.D,9-10.RL.2.D,9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  ee371457 | - | - | 9-10.RL.1.D | 1 |
|  bb6810c6 | 9-10.W.3.A.b | 9-10.RL.1.A,9-10.W.2.A | 9-10.RL.1.D,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  626b1598 | - | - | 9-10.RL.1.D | 1 |
|  3cb38b45 | 9-10.RL.2.D,9-10.W.3.A.b | 9-10.RL.1.D | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  6a67d91d | 9-10.RL.2.D,9-10.W.2.A,9-10.W.3.A.d | 9-10.W.3.A.a,9-10.W.3.A.b | 9-10.RL.1.D,9-10.W.2.A,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  ba4dd222 | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.c | 9-10.W.3.A.c,9-10.W.3.A.d | 9-10.RL.1.D | 1 |
|  2b57de84 | - | - | 9-10.RL.1.D,9-10.W.3.A.d | 1 |
|  2ca0566b | 9-10.W.3.A.c | 9-10.RL.1.D,9-10.W.3.A.a | 9-10.W.2.A,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 1 |

Thresholds (full-noctx): cutoff precision recall
  0.30  0.36  0.47
  0.50  0.36  0.47
  0.70  0.36  0.47
Finding reliability (full-noctx): 
| bin | count | mean_p | frac_true |
| --- | --- | --- | --- |
|  0.0-0.2 | 0 | 0.00 | 0.00 |
|  0.2-0.4 | 0 | 0.00 | 0.00|
|  0.4-0.6 | 1 | 0.58 | 1.00|
|  0.6-0.8 | 3 | 0.77 | 0.67|
|  0.8-1.0 | 33 | 0.90 | 0.55|
Met reliability (full-noctx): 
| bin | count | mean_p | frac_true |
| --- | --- | --- | --- |
|  0.0-0.2 | 1 | 0.18 | 1.00|
 | 0.2-0.4 | 21 | 0.30 | 0.86|
 | 0.4-0.6 | 42 | 0.50 | 0.90|
 | 0.6-0.8 | 36 | 0.71 | 0.92|
 | 0.8-1.0 | 2 | 0.81 | 1.00|
Not evident (full-noctx): 9-10.W.3.A.d x6, 9-10.W.3.A.a x5, 9-10.W.3.A.b x5, 9-10.W.3.A.c x5
Per-student (full-noctx): 
| student | expected | found | possible misses | LLM calls |
| --- | --- | --- | --- | --- |
|  ae665288 | 9-10.W.3.A.c,9-10.W.3.A.d | 9-10.RL.1.D,9-10.W.3.A.c,9-10.W.3.A.d | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.b | 1 |
|  7bcd1c55 | - | - | 9-10.RL.1.D,9-10.W.3.A.a,9-10.W.3.A.b | 1 |
|  cd09fa43 | - | 9-10.RL.1.D | 9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  1642ade4 | 9-10.RL.1.A,9-10.RL.1.D,9-10.RL.2.D | 9-10.RL.1.D,9-10.W.3.A.b | 9-10.W.3.A.a,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  078de1b2 | 9-10.RL.1.D,9-10.W.2.A,9-10.W.3.A.a | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 9-10.RL.1.A,9-10.RL.1.D | 1 |
|  d84b9109 | - | 9-10.RL.1.D | - | 1 |
|  c3369f37 | - | 9-10.RL.1.D | - | 1 |
|  12fa7d7f | 9-10.W.3.A.a | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 9-10.RL.1.D | 1 |
|  fcfa4ddb | - | 9-10.RL.1.D | 9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 1 |
|  9b7d8c48 | - | - | 9-10.RL.1.D,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.d | 1 |
| 31faee95 | - | - | 9-10.RL.1.D | 1 |
|  62be4d28 | 9-10.RL.1.A,9-10.RL.1.D | 9-10.RL.1.D,9-10.W.2.A,9-10.W.3.A.b | 9-10.RL.1.A,9-10.RL.2.D,9-10.W.3.A.a,9-10.W.3.A.c | 1 |
|  ee371457 | - | 9-10.RL.1.D | - | 1 |
|  bb6810c6 | 9-10.W.3.A.b | 9-10.RL.1.D,9-10.W.2.A | - | 1 |
|  626b1598 | - | - | 9-10.RL.1.D,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.d | 1 |
|  3cb38b45 | 9-10.RL.2.D,9-10.W.3.A.b | 9-10.RL.1.D | 9-10.W.2.A | 1 |
|  6a67d91d | 9-10.RL.2.D,9-10.W.2.A,9-10.W.3.A.d | 9-10.RL.1.D,9-10.W.3.A.a,9-10.W.3.A.c | 9-10.W.2.A,9-10.W.3.A.b,9-10.W.3.A.d | 1 |
|  ba4dd222 | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.c | 9-10.RL.1.D,9-10.W.3.A.b,9-10.W.3.A.c | 9-10.W.2.A,9-10.W.3.A.a,9-10.W.3.A.d | 1 |
|  2b57de84 | - | - | 9-10.RL.1.D | 1 |
|  2ca0566b | 9-10.W.3.A.c | 9-10.RL.1.D,9-10.W.3.A.a,9-10.W.3.A.b,9-10.W.3.A.c,9-10.W.3.A.d | 9-10.W.2.A | 1 |