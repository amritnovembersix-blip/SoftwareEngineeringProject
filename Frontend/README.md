# Frontend

React (Vite) app for the SASS MVP demo. It talks only to the backend (`Backend/`, port 8001),
never to the agentic service, so the service token stays out of the browser.

## Screens

| Who | Screen | Route |
|---|---|---|
| Everyone | Login, first-login guide, How SASS works, Missouri standards | `/login`, `/help`, `/standards` |
| Teacher | Home (each class and who needs attention) | `/` |
| Teacher | Class: Overview, Students (+ **Review class**), By assignment, Skill grid, Progress over time, Peer tutoring, Meetings | `/classrooms/:id/...` |
| Teacher | One skill across the class (every student x assignment) | `/classrooms/:id/skills/:code` |
| Teacher, principal | Student: summary and level-by-area chart, then tabs Skills, Flagged this term (agree / disagree / dismiss), Strengths, Peer tutoring, Meetings | `/classrooms/:id/students/:studentId/...` |
| Teacher | Assignments across classes, by unit; Compare classes | `/assignments`, `/compare` |
| Principal | School overview, grade comparison, Review quality (confidence and teacher answers) | `/`, `/grades/:grade`, `/review-quality` |
| Student | My progress (their own record only) | `/me` |

All calls go through `src/api.js`; the endpoints are listed in `Backend/README.md`.

## Run

Needs Node.js 18+ (`brew install node`).

```bash
cd Frontend
npm install
npm run dev
```

Open http://localhost:5173. The backend must be running on port 8001 (see `Backend/README.md`),
and for the Review class button the agentic service on port 8000 as well.

To point at a different backend, copy `.env.example` to `.env` and change `VITE_API_URL`.

## Demo

1. Load the demo data and start the backend and the agentic service as in `Backend/README.md`
   (*Set up from scratch*, steps 1 to 5)
2. `npm run dev`, log in as the teacher
3. **Review class on a class with late work.** On English 9 Period 1 the Students tab shows each
   student's essay on the latest assignment; students whose essay isn't reviewed yet read **Not
   reviewed yet**. Click **Review class**: it reviews only those essays (the bar counts just the new
   ones and shows the time elapsed; about 1.5 minutes per essay). When it's done, **See the N new
   results** shows the students it just reviewed, each marked **New**; **Show everyone** shows the class
4. Open a student to see the findings and answer them (agree / disagree / dismiss)
5. Log in as the principal: School overview and Review quality
6. Classroom 1.01 is the MVP class with nothing reviewed (20 essays; `LMS_SOURCE=jsonl`). Reset it
   for the next run: `cd AgenticAI && python -m agentic reset-reviews --classroom 1.01`
