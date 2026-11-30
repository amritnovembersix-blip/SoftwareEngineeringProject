# Snapshot: full review of both 2.00 classrooms (2026-11-29)

A Postgres data dump of what the **real reviewer** produced on every submission in the synthetic twin classrooms.
Use it to build and test the Backend and Frontend against real review output: false flags, real support levels,
root-cause links, trends, reteach groups and peer pairs.

It replaces `2026-11-15-graded-run`, which reviewed only 6 students per class with an older model and profile.
`fill-demo` still gives clean data straight from the answer key; this snapshot gives what the model actually said.

## What's in it

| | |
|---|---|
| Classrooms | `classroom_2.00-control` (English 9, Period 1) and `classroom_2.00-intervention` (Period 2); teacher `demo-teacher` |
| Students | 18 per class, **all reviewed** |
| Submissions | 799 (396 control on 22 assignments, 403 intervention on 24), dated 2027-01-12 to 2027-03-27 |
| Reviews | 159,742 verdicts, 2,334 findings, 4,789 observations, 343 root-cause links |
| Analytics | 8,170 concept statuses (with trends), 4,851 class-concept-week rows, 69 reteach groups (204 members), 47 peer-pair suggestions |
| Standards | 343 rows from `mls-ela-reviewable-v2.xlsx`, with real `gemini-embedding-001` embeddings (768 dimensions) |

The configuration was the v2 pipeline, `supervised` profile with Phase A (arbiter v2, cross-grade merge), on
`claude-haiku-5-5`: the same code as lab `main` at `ae47146` and team PR #38. The model still over-flags, so treat
findings as drafts, as the UI already does.

**Not included:** teacher responses (none yet), review policy and settings overrides, display labels (the
migrations insert those), and the `trend_insight` summary sentences (not built yet).

**Privacy:** IDs, codes, levels and short reasons only; no essay text. All data is synthetic.

## Load it

It needs a **fresh** database with all migrations applied (V1–V10). It uses the same classroom IDs as `fill-demo`, so
don't load both into one database. From the team repo root, with Docker running (Git Bash):

```bash
cd AgenticAI
docker compose down -v                      # wipes the local database
docker compose up -d postgres
docker compose up --exit-code-from flyway flyway
gunzip -c ../AgenticLab/data/snapshots/2026-11-29-full-run/data.sql.gz \
  | docker compose exec -T postgres sh -c 'psql -q -v ON_ERROR_STOP=1 --single-transaction -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Use Git Bash, not PowerShell: Windows PowerShell 5.1 re-encodes piped text and can corrupt the dump.

The load runs in one transaction: it either loads everything or nothing. The dump disables triggers while loading
(the rows already passed them when they were saved), so the database user must be a superuser, as the compose
`postgres` user is.

**Check:** `select count(*) from verdict;` should return 159742.

## How it was made

Both classes were swept through the agentic service (`POST /sweeps`) into a fresh V1–V10 database, followed by
`python -m agentic analyze` for each class. Seven reviews failed with connection errors while the laptop slept and
were retried by a second sweep, so every submission has one succeeded review.

The dump is `pg_dump --data-only --disable-triggers --no-owner --no-privileges --exclude-table=flyway_schema_history
--exclude-table=display_label`. The load was tested on a fresh V1–V10 database, and the row counts for submissions,
findings, verdicts, concept statuses and reteach groups matched the original.

The run used 25.3M input and 19.6M output tokens, about $12 at Haiku 5.5 prices.
