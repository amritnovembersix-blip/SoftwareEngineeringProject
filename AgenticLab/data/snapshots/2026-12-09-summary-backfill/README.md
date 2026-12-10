# Snapshot: 11 weeks of demo data with AI summaries (2026-12-09)

> **Superseded by `2026-12-10-summary-backfill`.** This one was made before the fill-demo fixes, so its findings
> start with "Demo data" and some segment numbers point past the end of a submission. Use the newer one.

A Postgres data dump of the 11-week `fill-demo` data for both 2.00 classrooms, plus the **AI summaries** a real model
wrote for it with `backfill-summaries`. Use it to build and test the summary screens: the teacher's assignment summary,
the student summary, the student overview and the open class report, without spending an API key.

The reviews here come from the **answer key** (`fill-demo`), not the real reviewer, so they are clean. For what the
real reviewer said, including its false flags, use `2026-11-29-full-run`, which has no summaries. Both use the same
classroom IDs, so don't load both into one database.

## What's in it

| | |
|---|---|
| Classrooms | `classroom_2.00-control` (English 9, Period 1) and `classroom_2.00-intervention` (Period 2); teacher `demo-teacher` |
| Students | 18 per class |
| Submissions | 799, weeks 1-11, dated 2027-01-12 to 2027-03-27 |
| Reviews (answer key) | 19,463 verdicts, 3,205 findings, 3,205 observations, 914 root-cause links |
| Analytics | 1,368 concept statuses, 648 class-concept-week rows, 33 reteach groups (94 members), 70 peer-pair suggestions |
| AI summaries | 799 teacher assignment summaries (`summary_assignment.v2`), 763 student summaries (`summary_student.v1`, released), 36 student overviews (`overview_student.v2`), all by `claude-haiku-5-5` |
| Class reports | One **open** report per class, on the latest assignment (`ela9v2-a22`), with 25 report-student rows; the student summaries for that assignment wait for it, as in a real run |
| Standards | 343 rows from `mls-ela-reviewable-v2.xlsx`, with embeddings |

**Not included:** teacher responses and comments (none yet), user accounts (`app_user`, empty), review policy and
settings overrides, display labels (the migrations insert those), and the analyst's chat history (its checkpoint tables
are made when the service starts).

**Privacy:** all data is synthetic. Summaries may quote a synthetic essay briefly (at most 15 words); no essay text is
stored otherwise.

## Load it

It needs a **fresh** database with migrations V1-V12 applied (V12 adds the summary tables). From the team repo root,
with Docker running (Git Bash):

```bash
cd AgenticAI
docker compose down -v                      # wipes the local database
docker compose up -d postgres
docker compose up --exit-code-from flyway flyway
gunzip -c ../AgenticLab/data/snapshots/2026-12-09-summary-backfill/data.sql.gz \
  | docker compose exec -T postgres sh -c 'psql -q -v ON_ERROR_STOP=1 --single-transaction -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Use Git Bash, not PowerShell: Windows PowerShell 5.1 re-encodes piped text and can corrupt the dump.

The load runs in one transaction. The dump disables triggers while loading (the summary tables have circular foreign
keys), so the database user must be a superuser, as the compose `postgres` user is.

**Check:** `select count(*) from assignment_summary;` should return 1562.

## How it was made

`fill-demo --through-week 11` into a fresh V1-V12 database, then `backfill-summaries --workers 8` (lab PR
GrouchoLarks/csci-5030-project#39). The output was checked for standard codes in sentences, segment numbers, student
ids and banned wording; 4 overviews that still had codes in their sentences were regenerated (the overview guard now
does that automatically).

The dump is `pg_dump --data-only --disable-triggers --no-owner --no-privileges --exclude-table=flyway_schema_history
--exclude-table=display_label`. The load was tested on a fresh V1-V12 database, and the row counts for verdicts,
summaries, overviews, concept statuses and class reports matched the original.
