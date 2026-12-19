# Bridgeon Learning Portal — refreshed build

## Version 4 — readability, layout and login-route fixes

This update preserves the existing role-specific Bridgeon design while improving its scale and alignment:

- Increased common interface typography, sidebar navigation labels, form controls, page headings and message text for better readability.
- Fixed the student messaging layout so the one-to-one conversation uses the full available width instead of reserving an empty advisor-roster column. The advisor inbox keeps its two-column student list + conversation layout.
- Rebuilt the leaderboard with aligned rank, student, course, score-progress and points columns; mobile layouts stack those elements without overlap.
- Removed the conflicting `/\<role>/dashboard` alias route. The general `/\<role>/\<page>` portal route now handles dashboard pages directly, preventing the alias from redirecting back to itself.
- Fixed authenticated homepage and login-page redirects to point directly to `portal(role, page='dashboard')`, avoiding references to nonexistent `student_dashboard`, `advisor_dashboard` and `admin_dashboard` endpoints.
- Kept the existing mobile navigation drawer and added more comfortable mobile spacing and font sizes.

Static validation completed for Python compilation, Jinja templates, JavaScript syntax and CSS parsing. Desktop and 390px mobile layouts were checked in Chromium using a rendered UI preview. A live Flask login/database integration test could not be run in the build environment because Flask dependencies were unavailable and package installation had no network access.


A new, responsive Bridgeon-style learning management system built with **Python, Flask, SQLAlchemy, PostgreSQL/SQLite, HTML, CSS and vanilla JavaScript**. It is a fresh implementation: it uses the original archive to understand the student workflow and course names, but does not reuse its HTML, CSS, JavaScript bundles or backend code.

## Demo accounts

The database is seeded automatically the first time the application starts. All sample records are synthetic and are visibly marked **DEMO ENVIRONMENT** inside the portal.

| Workspace | Demo name | Login email | Password |
|---|---|---|---|
| Student | Afham | `afham.demo@gmail.com` | `Afham@2026!` |
| Advisor | Athira Santhosh | `athira.demo@gmail.com` | `Athira@2026!` |
| Admin | Bridgeon Administrator | `admin.kpi@bridgeon.local` | `Bridgeon@KPI2026!` |


### Additional demo student accounts

| Student | Login email | Password |
|---|---|---|
| Irfan | `irfan.demo@gmail.com` | `Irfan@2026!` |
| Nihal KP | `nihal.kp.demo@gmail.com` | `Nihal@2026!` |
| Farzan | `farzan.demo@gmail.com` | `Farzan@2026!` |

All three are assigned to Athira Santhosh.

Login pages are `/login/student`, `/login/advisor` and `/login/admin`. The admin account is forced to change its password at first sign-in. The demo student and advisor passwords are intentionally kept stable for local testing; change or delete those accounts before production use.

The demo emails are login identifiers, not real mailboxes. SMTP is optional; without SMTP, newly created account credentials are shown to the creator to share securely.

## What's in the demo database

Afham is a Data Science learner, joined **27 April 2026**, and is in **month 7 of a 10-month programme** as of 17 December 2026. Irfan, Nihal KP and Farzan are also assigned to Athira and have their own course progress, attendance, review and fee histories. The profile includes an assigned advisor (Athira), Batch C72, branch, guardian/contact sample details and GitHub, LinkedIn and LeetCode links.

The seed creates enough data to exercise the screens rather than leaving empty cards:

- **Courses:** Foundation Course, Data Science AI/ML 2.0 and Data Science.
- **Syllabus:** 10 weeks per course, 7 daily topics per week (70 learning activities per course; 210 total).
- **Course progress:** Foundation and AI/ML are shown as completed; Data Science is in progress at 70%, with Week 8 unlocked and Weeks 9–10 locked.
- **Attendance:** roughly seven months of scheduled-day attendance records (Sundays excluded), with present, late, half-day, excused and absent outcomes.
- **Reviews:** 19 weekly review reports with four sample scores out of 10 and advisor remarks.
- **Leave:** historical approvals/rejections plus pending requests ready for the advisor to action.
- **Tasks:** completed, submitted, in-progress and pending project tasks.
- **Fees:** 16 historical receipt rows and 5 pending instalments; the demo outstanding amount is ₹33,240 (fines are shown separately).
- **Soft skills:** 46 sessions with 18 present and 28 absent attendance entries.
- **Other activity:** feedback assignments, advisor/student messages, notifications and three synthetic demo students (Irfan, Nihal KP and Farzan) under Athira.

Every sample record is test data, not a statement about real attendance, payment, academic performance or actual course completion.

## Course and topic progression

Each seeded course contains 10 weekly modules. Every week has Day 1–Day 5 guided topics, a Day 6 practical lab and a Day 7 weekly recap/quiz. Student progression works as follows:

1. The first week of the active course is unlocked.
2. The student marks each daily topic complete.
3. The **Finish week** action becomes available only after all seven topics are complete.
4. Finishing a week records its completion and unlocks the next week.
5. After all ten weeks are complete, **Finish course** marks the enrollment complete and unlocks the next course in the assigned learning path.

When an advisor creates a student or an admin assigns a starting course, the selected course and all later active catalogue courses are added to that student's learning path in catalogue order. The selected course starts unlocked; later courses remain locked until the previous course is finished. Advisors and admins can add courses, weeks and individual daily topics from Course catalogue. New content is stored in the database.

## Role boundaries

| Role | Can do | Cannot do |
|---|---|---|
| Admin | Create/disable advisors, manage all student accounts, assign advisors/courses, manage catalogues, inspect platform-wide leave and fees | Use another user's account credentials |
| Advisor | Create students, assign a course, manage only assigned students, record attendance, decide leave, assign/review tasks, publish reviews, assign feedback, manage soft skills and fees | View or change another advisor's students |
| Student | View personal dashboard, complete unlocked topics, request leave, submit tasks/feedback, view attendance/reviews/fees, message their advisor | Create their own account, mark themselves present, approve their own leave or access another student's records |

There is no public registration endpoint. Login credentials are checked against the selected workspace role, so a student account cannot sign in through Advisor or Admin login.

## Run locally on Windows

Requirements: Python 3.11 or newer.

```powershell
cd bridgeon_portal
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and set a unique `SECRET_KEY`. Keep `SEED_DEMO_DATA=true` for the requested demo accounts and sample history. For local development, use:

```env
DATABASE_URL=sqlite:///bridgeon.db
COOKIE_SECURE=false
SEED_DEMO_DATA=true
```

Start the application:

```powershell
python app.py
```

Open `http://127.0.0.1:5000`. Flask creates the SQLite database inside `instance/` and seeds the demo records on startup. Uploaded leave documents and resumes are stored in `instance/uploads/`.

## VPS deployment with PostgreSQL and Docker Compose

The included Compose setup runs PostgreSQL 16 and the Flask application under Waitress. PostgreSQL data is stored in a named Docker volume; uploads are stored in `./instance/uploads`.

1. Copy the project directory to your VPS and enter it.
2. Create an environment file:

   ```bash
   cp .env.example .env
   ```

3. Edit `.env` and use strong, unique values. At minimum, change:

   ```env
   SECRET_KEY=your-long-random-secret
   POSTGRES_PASSWORD=your-strong-database-password
   ADMIN_EMAIL=admin@your-domain.example
   ADMIN_PASSWORD=your-strong-initial-admin-password
   COOKIE_SECURE=true
   ```

4. Start the stack:

   ```bash
   docker compose up -d --build
   ```

5. Check startup:

   ```bash
   curl http://127.0.0.1:8000/health
   docker compose logs -f app
   ```

The application is bound to `127.0.0.1:8000` on the host. Configure Nginx with `deploy/nginx-bridgeon.conf`, replace the example domain and enable HTTPS (for example, with Certbot). Keep the secure session cookie enabled behind HTTPS.

### Optional account email delivery

Account creation works without email. Configure `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_FROM` and `MAIL_USE_TLS` in `.env` if you want new credentials emailed automatically. Without SMTP, the creator receives the generated temporary password in the portal confirmation message.

## Main features

### Student workspace

Dashboard graphs for attendance and review trends; course pathway and gated daily syllabus; profile and resume; attendance history; leave requests and status; task/project board and submissions; review scorecards; feedback assignments; soft-skill sessions; leaderboard; fee ledger and receipts; GitHub/LinkedIn/LeetCode shortcuts; advisor messages; notifications; password settings.

### Advisor workspace

Role-specific advisor dashboard and student roster; create student accounts using their Gmail; assign courses; add course weeks and daily topics; record attendance; approve/reject leave with notes; create tasks and review submissions; publish weekly review reports with four scored categories; assign feedback; schedule soft-skill sessions and mark attendance; create fee records; message assigned students.

### Admin workspace

Distinct admin control-centre dashboard; create and disable advisors; manage all student accounts; reassign student ownership and course; maintain the shared course catalogue; inspect platform leave and fee records; record fee payments.

## Project layout

```text
bridgeon_portal/
├── app.py                 # Routes, role checks, workflows and portal data
├── models.py              # SQLAlchemy models
├── demo_seed.py           # Demo courses and sample accounts/records
├── extensions.py          # Database, login and CSRF extensions
├── wsgi.py                # Production WSGI entry point
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── templates/              # Landing, role login and responsive portal
├── static/                 # Responsive CSS and small JS interactions
├── deploy/nginx-bridgeon.conf
└── instance/uploads/       # Persistent uploaded files
```

## Production notes and limitations

- Change the three demo credentials, especially the admin password. For a real VPS, set `SEED_DEMO_DATA=false` before first startup and use a clean production database. Turning the flag off stops future demo seeding; it does not delete demo records already written to a database.
- Set a unique `SECRET_KEY`; do not commit `.env` to source control.
- Passwords are stored as Werkzeug password hashes. Browser forms use CSRF protection. File downloads check role and advisor/student ownership.
- The reference portal showed attendance imported from a biometric system. This build uses advisor-managed attendance records; students cannot mark themselves present. A real biometric integration needs the device/vendor API and credentials.
- Fee records and receipt references are tracking features only. No UPI/card/payment gateway is connected.
- SMTP is optional and must be configured by the owner. No real emails are sent by default.
- The syllabus contains original sample lesson titles based on the three course names visible in the uploaded reference archive. Some day 6/7 entries are practical lab and recap activities added for a consistent 7-day learning structure.
- The leaderboard ranks the sum of demo review scores; it is a sample rule, not a recreation of a private Bridgeon scoring API.
- `db.create_all()` creates missing tables on first run. For future production schema changes, introduce Flask-Migrate/Alembic migrations before modifying an existing live VPS database.
- Python compilation, Jinja parsing, template render smoke tests across 35 role/page combinations, JavaScript syntax, syllabus counts (210 daily topics) and ZIP integrity checks were run while preparing this archive. A live Flask/browser test could not be run in the build environment because Flask runtime dependencies were not installed and package installation was unavailable. Install `requirements.txt` locally or let Docker build install them before first use.


## Demo roster (Athira Santhosh)

All demo records are synthetic and clearly marked in the UI. These accounts are seeded automatically when `SEED_DEMO_DATA=true`.

| Role | Email | Password |
|---|---|---|
| Student — Afham | `afham.demo@gmail.com` | `Afham@2026!` |
| Advisor — Athira Santhosh | `athira.demo@gmail.com` | `Athira@2026!` |
| Student — Irfan | `irfan.demo@gmail.com` | `Irfan@2026!` |
| Student — Nihal KP | `nihal.kp.demo@gmail.com` | `Nihal@2026!` |
| Student — Farzan | `farzan.demo@gmail.com` | `Farzan@2026!` |

Each student is assigned to Athira and receives a three-course learning path, lesson progress, attendance history, reviews, fee ledger, leave history, tasks, feedback and soft-skill attendance. Demo presence is simulated from Asia/Kolkata local time (08:44 arrival, 09:00–13:00 study, 13:00–14:30 break, 14:30–17:00 study, checkout at 17:00; Sundays off). It does not create fake authentication sessions or represent actual biometric hardware events.

Review reports show reviewer identity, review date, four score dimensions, percentage chart and written reviewer feedback.

## Latest update — private messaging, leave calendar and reviewer identity

- **Student chat permissions:** a student can only message their assigned advisor. There is no student-side recipient picker and no route to message another student or advisor.
- **Advisor inbox:** each assigned learner has a separate one-to-one thread. The roster refreshes independently, displays latest-message previews and unread counts, and sorts by recent activity. The open transcript refreshes every four seconds and groups messages by India-local date.
- **Read state:** opening a thread marks incoming messages read; sender-side ticks reflect the stored read state on the next refresh.
- **Reviewer vs advisor:** every report stores the subject reviewer's name and specialist role separately from the advisor who coordinates/publishes the report. Seeded Maths/Statistics reviews map to Roy Menon, Python/Data Science to Anjali Nair, SQL/Analytics to Naveen Kumar, Soft Skills to Meera Thomas, projects to Joseph Mathew and Web Development to Arjun Varma. New advisor-created reports require a subject reviewer to be selected.
- **Multiple-date leave request:** students can select individual dates across months in one calendar. Today and future dates are selectable; past dates are disabled in the browser and rejected again on the server. Pending/approved leave dates cannot be requested twice. Non-consecutive dates remain stored as the exact selection rather than being treated as a continuous range.
- **Demo data refresh:** the synthetic peer accounts use demo seed version 3. On the next startup with `SEED_DEMO_DATA=true`, the three demo peers (Irfan, Nihal KP and Farzan) have their old synthetic history refreshed once with their separate profile/course/progress/attendance/review/task/fee/chat records. Afham's account is not cleared by this peer refresh. Do not use the demo accounts as real production accounts.

The chat is near-real-time polling (four-second refresh), not a WebSocket/push-notification service. The live clock and demo presence are based on Asia/Kolkata local time. Production attendance should come from an authorised attendance source, not the demo simulator.
