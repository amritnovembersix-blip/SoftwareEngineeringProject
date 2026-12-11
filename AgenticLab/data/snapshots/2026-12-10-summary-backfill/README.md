# Snapshot: 11 weeks of demo data with AI summaries (2026-12-10)

A Postgres data dump of the 11-week `fill-demo` data for both 2.00 classrooms, plus the **AI summaries** a real model
wrote for it with `backfill-summaries`. Load it to get a working SASS with summaries, overviews and open class reports
without spending an API key.

**Use this one instead of `2026-12-09-summary-backfill`.** That snapshot was made before the fill-demo fixes: its
findings start with "Demo data", and its segment numbers can point past the end of a submission. This one has neither.

The reviews come from the **answer key** (`fill-demo`), not the real reviewer, so they are clean. For what the real
reviewer said, including its false flags, use `2026-11-29-full-run`, which has no summaries. All three use the same
classroom IDs, so load only one into a database.

## What's in it

| | |
|---|---|
| Classrooms | `classroom_2.00-control` (English 9, Period 1) and `classroom_2.00-intervention` (Period 2); teacher `demo-teacher` |
| Students | 18 per class |
| Submissions | 799, weeks 1-11, dated 2027-01-12 to 2027-03-27 |
| Reviews (answer key) | 19,463 verdicts, 3,205 findings, 3,205 observations |
| Analytics | Two analysis runs (after week 7 and after week 11): 2,628 concept statuses, 62 reteach groups, 102 peer-pair suggestions; the `_latest` views show the week-11 run |
| AI summaries | 799 teacher assignment summaries, 763 student summaries (released), 72 student overviews (two per student, after week 7 and after week 11, so the overview history shows), all by `claude-haiku-5-5` |
| Class reports | One **open** report per class on the latest assignment (`ela9v2-a22`), plus the two week-7 reports closed as incomplete; 56 report-student rows |
| Standards | 343 rows from `mls-ela-reviewable-v2.xlsx`, with embeddings |

**Not included:** user accounts (`app_user`; create your own with the backend's `scripts/create_user.py`), the
backend's `assignment_info` (fill it with `scripts/load_assignment_info.py`), meetings, teacher responses and comments
(none yet), review policy and settings overrides, display labels (the migrations insert those), and the analyst's chat
history (its checkpoint tables are made when the agentic service starts).

**Privacy:** all data is synthetic. Summaries may quote a synthetic essay briefly; no essay text is stored otherwise.

## Load it

It needs an **empty** database with migrations V1-V12 applied. Don't run `load-standards` or `fill-demo` first: the
snapshot has the standards and the reviews, and the load stops on the duplicates.

From `AgenticAI/`, with Docker running (PowerShell or Git Bash):

```powershell
docker compose down -v
docker compose up -d postgres
docker compose up --exit-code-from flyway flyway
docker compose cp ..\AgenticLab\data\snapshots\2026-12-10-summary-backfill\data.sql.gz postgres:/tmp/data.sql.gz
docker compose exec -T postgres sh -c 'gunzip -c /tmp/data.sql.gz | psql -q -v ON_ERROR_STOP=1 --single-transaction -U "$POSTGRES_USER" -d "$POSTGRES_DB" && rm /tmp/data.sql.gz'
```

`docker compose down -v` **deletes the local database**. It matters even on a machine that has run SASS before: the
compose project is always named `sass-agentic`, so every checkout shares one database volume, and without it the load
lands on top of old data.

The file is copied into the container and unpacked there, so nothing is piped through PowerShell (Windows PowerShell
5.1 re-encodes piped text and would corrupt the dump). The load runs in one transaction. The dump disables triggers
while loading (the summary tables have circular foreign keys), so the database user must be a superuser, as the
compose `postgres` user is.

Then apply `Backend/migrations/002_backend_additions.sql`, load `assignment_info`, create the user accounts, and start
the agentic service (`docker compose up -d --build agentic`).

**Check:** `select count(*) from assignment_summary;` should return 1562, and `select count(*) from student_overview;`
72.

## How it was made

`fill-demo --reset --through-week 7` with the fixed fill-demo (lab PR GrouchoLarks/csci-5030-project#44), then
`backfill-summaries --through-week 7`; then `fill-demo --through-week 11` and `backfill-summaries --through-week 11`,
which add only the new weeks. No finding contains "Demo data".

The dump is `pg_dump --data-only --disable-triggers --no-owner --no-privileges`, excluding `flyway_schema_history`,
`display_label`, `app_user`, `assignment_info`, `meeting` and the four `checkpoint*` tables. The load was tested on an
empty V1-V12 database with the steps above, in PowerShell: row counts for verdicts, findings, observations,
submissions, summaries, overviews, concept statuses, class reports, reteach groups, peer pairs and standards matched
the source, and Backend `002` applied cleanly afterward.

The first version of this dump also held the old MVP class `classroom_1.01` (its classroom, one assignment, 20
students and their enrollments, none reviewed), which made a third class appear for the teacher. Those 42 rows were
removed on 2026-12-10; the load was retested on an empty V1-V12 database (2 classrooms, 36 students, and the summary,
overview, verdict and finding counts above unchanged).
