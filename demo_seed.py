"""Idempotent demo dataset for the Bridgeon LMS redesign.

All records created here are TEST DATA. They are stored in the same database as
normal portal records so every workflow can be exercised end-to-end.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import os
from decimal import Decimal
import random
import secrets

from extensions import db
from models import (
    User, Course, Module, Lesson, LessonProgress, ModuleCompletion,
    CourseEnrollment, Attendance, LeaveRequest, Task, Review,
    FeedbackAssignment, SoftSkillSession, SoftSkillAttendance,
    FeeRecord, Notification, Comment, ScheduledReview,
)



def _india_now():
    return datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)

DEMO_ADVISOR_EMAIL = "athira.demo@gmail.com"
DEMO_ADVISOR_PASSWORD = "Athira@2026!"
DEMO_STUDENT_EMAIL = "afham.demo@gmail.com"
DEMO_STUDENT_PASSWORD = "Afham@2026!"
DEMO_STUDENTS = [
    ("Irfan", "irfan.demo@gmail.com", "Irfan@2026!", "Data Science"),
    ("Nihal KP", "nihal.kp.demo@gmail.com", "Nihal@2026!", "Data Science AI/ML 2.0"),
    ("Farzan", "farzan.demo@gmail.com", "Farzan@2026!", "Data Science"),
]

# Each week has five guided topics, a practical lab and a weekly review.
# This keeps each course at 10 weeks × 7 daily learning activities.
CURRICULA = {
    "Foundation Course": {
        "description": "A practical foundation in web development, programming basics, Git and building a responsive website.",
        "duration": "10 weeks · foundation track",
        "weeks": [
            ("Web orientation & HTML", ["How the web works: browser, server and URL", "HTML document structure and semantic tags", "Headings, paragraphs, lists and links", "Images, tables and accessible forms", "Semantic page sections and clean markup"]),
            ("CSS essentials", ["CSS syntax, selectors and the cascade", "Box model: margin, padding and borders", "Typography, colours and design tokens", "Display, positioning and stacking context", "Flexbox layouts and alignment patterns"]),
            ("Responsive layouts", ["CSS Grid fundamentals", "Relative units: rem, em, %, vw and vh", "Mobile-first responsive design", "Media queries and breakpoint strategy", "Responsive navigation, cards and tables"]),
            ("Bootstrap & UI systems", ["Bootstrap containers and grid system", "Spacing, colour and typography utilities", "Buttons, forms, alerts and badges", "Navigation bars, modals and cards", "Building consistent reusable page sections"]),
            ("JavaScript foundations", ["Variables, constants and primitive types", "Operators, comparisons and conditions", "Loops and control flow", "Functions, parameters and return values", "Arrays, objects and basic data structures"]),
            ("DOM and browser interactions", ["Selecting and updating DOM elements", "Events, event bubbling and delegation", "Form validation and helpful error states", "Local storage and JSON serialisation", "Building an interactive task tracker"]),
            ("Git, GitHub & collaboration", ["Git repository, status and staging", "Commits, branches and merge basics", "GitHub repositories and README files", "Pull requests and resolving conflicts", "Publishing a project with GitHub Pages"]),
            ("APIs and asynchronous JavaScript", ["HTTP methods, status codes and JSON", "Fetch API and promises", "Async and await with error handling", "Loading, empty and failure UI states", "Connect a front end to a public API"]),
            ("Frontend project engineering", ["Component thinking and reusable sections", "Accessibility and keyboard navigation", "Performance, image sizing and lazy loading", "Browser testing and responsive QA", "Polish a multi-page portfolio website"]),
            ("Foundation capstone", ["Plan the website and define user stories", "Build the responsive page structure", "Add interactive features and validation", "Deploy, test and document the project", "Present the project and complete the final review"]),
        ],
    },
    "Data Science AI/ML 2.0": {
        "description": "A structured bridge from Python, SQL and analytics to statistics, mathematical foundations and introductory machine learning.",
        "duration": "10 weeks · AI/ML track",
        "weeks": [
            ("Python fundamentals", ["Python syntax, variables and data types", "Conditions, loops and control flow", "Functions, scope and reusable code", "Lists, tuples, sets and dictionaries", "Files, exceptions and virtual environments"]),
            ("FastAPI foundations", ["HTTP, REST and API request lifecycle", "Create routes and query parameters", "Pydantic models and request validation", "CRUD endpoints and response codes", "Run and document an API with Swagger"]),
            ("SQL fundamentals", ["Relational databases, tables and keys", "SELECT, WHERE, ORDER BY and LIMIT", "Aggregate functions and GROUP BY", "INNER, LEFT and RIGHT joins", "Subqueries and practical reporting queries"]),
            ("SQL advanced", ["CTEs and readable query structure", "Window functions and ranking", "CASE expressions and conditional logic", "Indexes, query plans and optimisation", "Transactions and data integrity"]),
            ("Power BI fundamentals", ["Import data and understand Power Query", "Clean, transform and shape data", "Build relationships and a star schema", "DAX measures and calculated columns", "Design an interactive report dashboard"]),
            ("Power BI mini project", ["Define KPIs and business questions", "Prepare a multi-table dataset", "Create measures and comparison metrics", "Build slicers, drill-through and tooltips", "Present an insight-led dashboard"]),
            ("Descriptive statistics & probability", ["Population, sample and data types", "Mean, median, mode and quantiles", "Variance, standard deviation and IQR", "Probability rules and conditional probability", "Common distributions and visual intuition"]),
            ("Inferential statistics", ["Sampling methods and sampling bias", "Central Limit Theorem intuition", "Confidence intervals and standard error", "Hypothesis testing and p-values", "Correlation, regression and interpretation"]),
            ("Python libraries, scraping & EDA", ["NumPy arrays, shape and broadcasting", "Pandas selection, groupby and merge", "Matplotlib and visual storytelling", "Web scraping, HTML parsing and ethics", "End-to-end exploratory data analysis"]),
            ("Mathematics & basic machine learning", ["Vectors, matrices and linear algebra", "Distance metrics and dimensionality reduction", "Derivatives, gradients and optimisation", "Gradient descent, scaling and loss", "Train a first regression and classification model"]),
        ],
    },
    "Data Science": {
        "description": "A complete applied data science path covering Python, analytics, statistics, machine learning, deployment and a portfolio capstone.",
        "duration": "10 weeks · 10-month bootcamp pathway",
        "weeks": [
            ("Python for data science", ["Python refresh: data types and control flow", "Functions, comprehensions and modules", "Object-oriented programming essentials", "Working with files, CSV and JSON", "Writing clean scripts and reusable pipelines"]),
            ("NumPy, Pandas & data handling", ["NumPy arrays, dimensions and vectorisation", "Pandas Series, DataFrames and indexing", "Missing values, duplicates and data types", "GroupBy, merge, pivot and reshaping", "Efficient processing with chunks and dtypes"]),
            ("SQL & data pipelines", ["Relational modelling and normalisation", "Joins, CTEs and analytical SQL", "Window functions for business metrics", "Python-to-SQL data workflows", "Build a repeatable ETL pipeline"]),
            ("Exploratory data analysis", ["Ask questions and inspect the dataset", "Univariate and bivariate analysis", "Outliers, skewness and data quality", "Matplotlib charts and storytelling", "Write an EDA report with recommendations"]),
            ("Statistics & probability", ["Descriptive statistics and spread", "Probability distributions and Bayes rule", "Sampling, CLT and confidence intervals", "Hypothesis tests and practical significance", "Correlation, covariance and statistical traps"]),
            ("Feature engineering & preprocessing", ["Train-test split and leakage prevention", "Categorical encoding and scaling", "Feature creation and selection", "Pipelines, ColumnTransformer and validation", "Build a reusable preprocessing workflow"]),
            ("Supervised machine learning", ["Linear and logistic regression", "Decision trees and ensemble intuition", "K-nearest neighbours and SVM overview", "Classification metrics and confusion matrix", "Cross-validation and hyperparameter tuning"]),
            ("Unsupervised learning & model insight", ["K-Means clustering and elbow method", "DBSCAN and density-based clustering", "PCA and dimensionality reduction", "Anomaly detection with Isolation Forest", "Evaluate clusters and explain business segments"]),
            ("Time series & model deployment", ["Time series structure and stationarity", "ARIMA, seasonal patterns and evaluation", "Save models with Joblib and pipelines", "Serve predictions with Flask or FastAPI", "Logging, input validation and deployment checks"]),
            ("Data science capstone & career readiness", ["Define a problem and success metric", "Prepare data and build a baseline", "Train, evaluate and improve the model", "Deploy the project and write documentation", "Portfolio presentation and final review"]),
        ],
    },
}


def _user_by_email(email):
    return User.query.filter_by(email=email.lower()).first()


def _create_user(name, email, password, role, **fields):
    user = _user_by_email(email)
    if user:
        user.name = name
        user.role = role
        user.is_active = True
        for key, value in fields.items():
            setattr(user, key, value)
        if password:
            user.set_password(password)
        return user
    user = User(name=name, email=email.lower(), role=role, **fields)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    return user


def _seed_courses():
    courses = {}
    for index, (name, outline) in enumerate(CURRICULA.items(), start=1):
        course = Course.query.filter_by(name=name).first()
        if not course:
            course = Course(name=name)
            db.session.add(course)
            db.session.flush()
        course.description = outline["description"]
        course.duration = outline["duration"]
        course.course_type = "Offline"
        course.is_active = True
        courses[name] = course

        existing = Module.query.filter_by(course_id=course.id).order_by(Module.position.asc()).all()
        # Rebuild a legacy or partial syllabus so every course consistently has
        # ten ordered weeks and the exact seven daily topics in this curriculum.
        expected_content = []
        for week_number, (week_name, day_topics) in enumerate(outline["weeks"], start=1):
            topics = list(day_topics) + [
                f"Day 6: Practical lab — {week_name.lower()}",
                "Day 7: Weekly recap, quiz and reflection",
            ]
            expected_content.append((f"Week {week_number:02d} · {week_name}", topics))

        has_complete_daily_content = len(existing) == 10
        if has_complete_daily_content:
            for module, (expected_title, expected_topics) in zip(existing, expected_content):
                actual_topics = [
                    lesson.title for lesson in Lesson.query.filter_by(module_id=module.id).order_by(Lesson.position.asc()).all()
                ]
                actual_expected_titles = [f"Day {day}: {topic}" for day, topic in enumerate(expected_topics, start=1)]
                if module.title != expected_title or actual_topics != actual_expected_titles:
                    has_complete_daily_content = False
                    break
        needs_rebuild = not has_complete_daily_content
        if needs_rebuild:
            old_module_ids = [module.id for module in existing]
            old_lesson_ids = [lesson.id for module in existing for lesson in Lesson.query.filter_by(module_id=module.id).all()]
            if old_lesson_ids:
                LessonProgress.query.filter(LessonProgress.lesson_id.in_(old_lesson_ids)).delete(synchronize_session=False)
            if old_module_ids:
                ModuleCompletion.query.filter(ModuleCompletion.module_id.in_(old_module_ids)).delete(synchronize_session=False)
            for module in existing:
                Lesson.query.filter_by(module_id=module.id).delete(synchronize_session=False)
                db.session.delete(module)
            db.session.flush()

            for week_number, (week_name, day_topics) in enumerate(outline["weeks"], start=1):
                module = Module(
                    course_id=course.id,
                    title=f"Week {week_number:02d} · {week_name}",
                    description=f"Week {week_number} of 10. Complete each day topic, then finish the week to unlock the next learning block.",
                    position=week_number,
                )
                db.session.add(module)
                db.session.flush()
                topics = list(day_topics) + [
                    f"Day 6: Practical lab — {week_name.lower()}",
                    f"Day 7: Weekly recap, quiz and reflection",
                ]
                for day, topic in enumerate(topics, start=1):
                    db.session.add(Lesson(
                        module_id=module.id,
                        title=f"Day {day}: {topic}",
                        description=(
                            f"Learning focus: {topic}. Work through the concept, write a small example, "
                            "test your understanding and record one takeaway in your learning notes."
                        ),
                        position=day,
                    ))
    db.session.flush()
    return courses


def _add_notification(user_id, title, message, days_ago=0, read=True):
    when = _india_now() - timedelta(days=days_ago)
    db.session.add(Notification(user_id=user_id, title=title, message=message, is_read=read, created_at=when))


def _reviewer_feedback(index):
    feedback = [
        "You understand the core idea. In the next session, explain the reasoning before showing the code.",
        "Good improvement this week. Your next step is to solve the same problem independently without hints.",
        "Your SQL output is correct. Work on query readability and explain why you selected each join.",
        "The project structure is clean. Add a concise README and document assumptions in the notebook.",
        "Good EDA approach. Check missing values and outliers before deciding which visualisations to use.",
        "Strong task completion. Keep your attendance consistent and submit work before the deadline.",
        "Revise probability fundamentals. I want you to explain the intuition, not just quote the formula.",
        "Communication is improving. Present your result in a clear problem → method → outcome sequence.",
        "Very good dashboard walkthrough. The KPI choices were relevant and your explanation was structured.",
        "Good Pandas progress. Practise groupby, merge and pivot operations on a fresh dataset.",
        "You are becoming more independent. Keep challenging yourself with problems you have not seen before.",
        "Your submission is solid. Improve time management so the final documentation is not rushed.",
        "Good presentation. Add evidence for each data-cleaning decision and keep a reproducible workflow.",
        "The charts are appropriate. Improve the written insight under each chart so a business user understands it.",
        "Good validation practice. Double-check leakage and use cross-validation for a more reliable estimate.",
        "Model performance is improving. Explain the trade-off between precision and recall for this use case.",
        "You made progress on the ML project. Review feature scaling and compare a simple baseline first.",
        "This week needs attention: improve punctuality and close the pending work before taking new tasks.",
        "You have made steady progress. Focus on consistency, revision and explaining your decisions clearly.",
    ]
    return feedback[(index - 1) % len(feedback)]


def _reviewer_for(index, title=""):
    """Choose the domain reviewer, not the advisor who coordinates the student."""
    reviewers = {
        "math": ("Roy Menon", "Mathematics & Statistics Reviewer"),
        "statistics": ("Roy Menon", "Mathematics & Statistics Reviewer"),
        "probability": ("Roy Menon", "Mathematics & Statistics Reviewer"),
        "python": ("Anjali Nair", "Python & Data Science Reviewer"),
        "pandas": ("Anjali Nair", "Python & Data Science Reviewer"),
        "machine learning": ("Anjali Nair", "Python & Data Science Reviewer"),
        "sql": ("Naveen Kumar", "SQL & Analytics Reviewer"),
        "power bi": ("Naveen Kumar", "SQL & Analytics Reviewer"),
        "analytics": ("Naveen Kumar", "SQL & Analytics Reviewer"),
        "communication": ("Meera Thomas", "Communication & Soft Skills Reviewer"),
        "presentation": ("Meera Thomas", "Communication & Soft Skills Reviewer"),
        "soft skill": ("Meera Thomas", "Communication & Soft Skills Reviewer"),
        "project": ("Joseph Mathew", "Project & Capstone Reviewer"),
        "capstone": ("Joseph Mathew", "Project & Capstone Reviewer"),
        "web": ("Arjun Varma", "Frontend & Web Development Reviewer"),
        "html": ("Arjun Varma", "Frontend & Web Development Reviewer"),
        "css": ("Arjun Varma", "Frontend & Web Development Reviewer"),
        "javascript": ("Arjun Varma", "Frontend & Web Development Reviewer"),
        "git": ("Arjun Varma", "Frontend & Web Development Reviewer"),
    }
    lowered = (title or "").lower()
    for keyword, reviewer in reviewers.items():
        if keyword in lowered:
            return reviewer
    rotation = [reviewers["math"], reviewers["python"], reviewers["sql"], reviewers["communication"], reviewers["project"], reviewers["web"]]
    return rotation[(index - 1) % len(rotation)]


def _clear_peer_demo_history(student):
    """Reset only the synthetic peer accounts once when upgrading the demo seed."""
    for model in [Comment, SoftSkillAttendance, LessonProgress, ModuleCompletion,
                  CourseEnrollment, Attendance, LeaveRequest, Task, Review,
                  FeedbackAssignment, FeeRecord]:
        model.query.filter_by(student_id=student.id).delete(synchronize_session=False)
    Notification.query.filter_by(user_id=student.id).delete(synchronize_session=False)


def _seed_peer_history(student, advisor, courses, profile):
    """Create an intentionally different, believable profile and history per learner."""
    today = _india_now().date()
    student.name = profile['name']
    student.created_at = datetime.combine(profile['joined'], datetime.min.time()) + timedelta(hours=profile['join_hour'])
    student.batch = profile['batch']
    student.phone = profile['phone']
    student.branch = profile['branch']
    student.qualification = profile['qualification']
    student.guardian_name = profile['guardian']
    student.guardian_phone = profile['guardian_phone']
    student.address = profile['address']
    student.github = profile['github']
    student.linkedin = profile['linkedin']
    student.leetcode = profile['leetcode']
    student.advisor_id = advisor.id
    student.must_change_password = False
    student.is_active = True

    catalog = [courses['Foundation Course'], courses['Data Science AI/ML 2.0'], courses['Data Science']]
    active_course = courses[profile['course']]
    active_position = catalog.index(active_course)
    student.course_id = active_course.id
    for position, course in enumerate(catalog, start=1):
        enrollment = CourseEnrollment(
            student_id=student.id, course_id=course.id, sequence=position,
            status=('Completed' if position - 1 < active_position else ('In Progress' if position - 1 == active_position else 'Locked')),
            started_at=datetime.combine(profile['joined'] + timedelta(days=(position - 1) * 19), datetime.min.time()) if position - 1 <= active_position else None,
        )
        if enrollment.status == 'Completed':
            enrollment.completed_at = enrollment.started_at + timedelta(days=24)
        db.session.add(enrollment)
        modules = Module.query.filter_by(course_id=course.id).order_by(Module.position.asc()).all()
        completed_weeks = 10 if position - 1 < active_position else (profile['weeks'] if position - 1 == active_position else 0)
        for module in modules[:completed_weeks]:
            for lesson in Lesson.query.filter_by(module_id=module.id).order_by(Lesson.position.asc()).all():
                db.session.add(LessonProgress(
                    student_id=student.id, lesson_id=lesson.id, is_complete=True,
                    completed_at=datetime.combine(profile['joined'], datetime.min.time()) + timedelta(days=module.position * 3 + lesson.position),
                ))
            db.session.add(ModuleCompletion(
                student_id=student.id, module_id=module.id,
                completed_at=datetime.combine(profile['joined'], datetime.min.time()) + timedelta(days=module.position * 3 + 7),
            ))

    # Attendance profile is distinct: different start dates, punctuality rates and punch times.
    rng = random.Random(profile['seed'])
    current = profile['joined']
    while current <= today:
        if current.weekday() < 6:
            roll = rng.random()
            if roll < profile['present_rate']:
                status = 'Present'
            elif roll < profile['present_rate'] + 0.09:
                status = 'Late'
            elif roll < profile['present_rate'] + 0.14:
                status = 'Half Day'
            elif roll < profile['present_rate'] + 0.18:
                status = 'Excused'
            else:
                status = 'Absent'
            check_in = rng.choice(['08:38 AM', '08:51 AM', '08:57 AM']) if status == 'Present' else ('09:18 AM' if status == 'Late' else '09:06 AM')
            check_out = rng.choice(['04:52 PM', '05:04 PM', '05:17 PM']) if status in {'Present', 'Late'} else ('01:30 PM' if status == 'Half Day' else '')
            minutes = rng.randint(375, 410) if status == 'Present' else (rng.randint(340, 370) if status == 'Late' else (235 if status == 'Half Day' else 0))
            db.session.add(Attendance(
                student_id=student.id, advisor_id=advisor.id, attendance_date=current,
                status=status, check_in=check_in, check_out=check_out, work_minutes=minutes,
                remarks='Synthetic biometric demo record' if status != 'Present' else '',
                created_at=datetime.combine(current, datetime.min.time()) + timedelta(hours=18),
            ))
        current += timedelta(days=1)

    # Different number of reviews, scores, reviewer specialists and written feedback per student.
    review_titles = profile['review_titles']
    for index in range(profile['review_count']):
        review_day = profile['joined'] + timedelta(days=14 + index * profile['review_gap'])
        if review_day > today:
            break
        review_title = review_titles[index % len(review_titles)]
        reviewer_name, reviewer_role = _reviewer_for(index + profile['reviewer_offset'], review_title)
        base = profile['score_base'] + ((index % 4) - 1.5) * 0.28
        scores = [max(4.0, min(10.0, round(base + offset, 1))) for offset in profile['score_offsets']]
        db.session.add(Review(
            student_id=student.id, advisor_id=advisor.id,
            title=review_title, week=f"Week {index + 1:02d}",
            review_date=review_day, technical_score=scores[0], task_score=scores[1],
            attendance_score=scores[2], discipline_score=scores[3],
            reviewer_name=reviewer_name, reviewer_role=reviewer_role,
            reviewer_feedback=profile['review_feedback'][index % len(profile['review_feedback'])],
            remarks=profile['review_remarks'][index % len(profile['review_remarks'])],
            created_at=datetime.combine(review_day, datetime.min.time()) + timedelta(hours=profile['review_hour']),
        ))

    # Distinct leave decisions and one pending future request for each peer.
    leave_samples = profile['leave_samples']
    for index, (start, end, leave_type, reason, status) in enumerate(leave_samples):
        db.session.add(LeaveRequest(
            student_id=student.id, advisor_id=advisor.id, start_date=start, end_date=end,
            selected_dates=','.join((start + timedelta(days=offset)).isoformat() for offset in range((end-start).days + 1)),
            leave_type=leave_type, description=reason, status=status,
            advisor_note='Approved. Please catch up on the missed lessons.' if status == 'Approved' else 'Please discuss this request with your advisor.',
            reviewed_at=datetime.combine(end + timedelta(days=1), datetime.min.time()),
            created_at=datetime.combine(start - timedelta(days=3), datetime.min.time()),
        ))
    future_day = today + timedelta(days=profile['pending_offset'])
    db.session.add(LeaveRequest(
        student_id=student.id, advisor_id=advisor.id, start_date=future_day, end_date=future_day,
        selected_dates=future_day.isoformat(), leave_type=profile['pending_type'],
        description=profile['pending_reason'], status='Pending',
        created_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=profile['join_hour']),
    ))

    # A different task board per student; includes completed, submitted and active work.
    for index, task in enumerate(profile['tasks']):
        title, description, status, days_offset, repo = task
        created = _india_now() - timedelta(days=24 + index * 3 + profile['seed'] % 4)
        db.session.add(Task(
            student_id=student.id, advisor_id=advisor.id, title=title, description=description,
            due_date=today + timedelta(days=days_offset), status=status, repository_url=repo,
            submission_note='Notebook, README and implementation notes are attached.' if repo else '',
            advisor_feedback='Good work. Add a short explanation of your design choices.' if status == 'Completed' else '',
            created_at=created, submitted_at=created + timedelta(days=2) if status in {'Submitted', 'Completed'} else None,
        ))

    # Personalised fees and receipt references.
    for index, (label, amount, day, status, fine) in enumerate(profile['fees']):
        db.session.add(FeeRecord(
            student_id=student.id, advisor_id=advisor.id, label=label,
            amount=Decimal(str(amount)), due_date=day, status=status,
            fine=Decimal(str(fine)), receipt_number=f"BR-{profile['receipt_prefix']}-{index+1:04d}" if status == 'Paid' else '',
            paid_at=datetime.combine(day, datetime.min.time()) + timedelta(hours=12) if status == 'Paid' else None,
        ))

    # Attach each learner to the same training programme but give them different outcomes.
    sessions = SoftSkillSession.query.filter_by(advisor_id=advisor.id).order_by(SoftSkillSession.starts_at.asc()).limit(18).all()
    for index, session in enumerate(sessions):
        present = ((index + profile['seed']) % profile['soft_cycle']) < profile['soft_present']
        db.session.add(SoftSkillAttendance(
            session_id=session.id, student_id=student.id,
            status='Present' if present else 'Absent',
            remarks='Participated in the group exercise.' if present else 'Marked absent in the demo register.',
        ))

    for index, feedback in enumerate(profile['feedback']):
        title, prompt, status, response = feedback
        db.session.add(FeedbackAssignment(
            student_id=student.id, advisor_id=advisor.id, title=title, description=prompt,
            due_date=today + timedelta(days=index * 4 - 3), status=status, response=response,
            submitted_at=_india_now() - timedelta(days=index + 2) if status == 'Completed' else None,
        ))

    for index, (sender, message) in enumerate(profile['messages']):
        db.session.add(Comment(
            student_id=student.id, advisor_id=advisor.id, sender_id=advisor.id if sender == 'advisor' else student.id,
            message=message, is_read=False,
            created_at=datetime.utcnow() - timedelta(days=7-index, hours=profile['seed'] % 5),
        ))

    for index, (title, message, days_ago, is_read) in enumerate(profile['notifications']):
        _add_notification(student.id, title, message, days_ago, is_read)

    student.demo_seed_version = 3
    db.session.flush()


def _seed_student_history(student, advisor, courses, demo_peers):
    rng = random.Random(42)
    today = _india_now().date()
    join_date = date(2026, 4, 27)
    student.created_at = datetime(2026, 4, 27, 9, 30)
    student.batch = "C72"
    student.phone = "+91 98765 01234"
    student.branch = "Kakkanchery"
    student.qualification = "Plus Two · 2026"
    student.guardian_name = "Nasar K.P."
    student.guardian_phone = "+91 90000 00000"
    student.address = "Edapal, Malappuram, Kerala"
    student.github = "AfhamAI"
    student.linkedin = "mohamed-afham-33bb05409"
    student.leetcode = "BMspbCYIJN"

    # The sample learning path mirrors the reference course order: Foundation → AI/ML → Data Science.
    course_order = [courses["Foundation Course"], courses["Data Science AI/ML 2.0"], courses["Data Science"]]
    for sequence, course in enumerate(course_order, start=1):
        enrollment = CourseEnrollment.query.filter_by(student_id=student.id, course_id=course.id).first()
        if not enrollment:
            enrollment = CourseEnrollment(student_id=student.id, course_id=course.id, sequence=sequence)
            db.session.add(enrollment)
        enrollment.sequence = sequence
        course_start_dates = {
            1: datetime(2026, 4, 27),
            2: datetime(2026, 5, 23),
            3: datetime(2026, 6, 27),
        }
        course_start = course_start_dates[sequence]
        if sequence < 3:
            enrollment.status = "Completed"
            enrollment.started_at = course_start
            enrollment.completed_at = course_start + timedelta(days=25 if sequence == 1 else 34)
        else:
            enrollment.status = "In Progress"
            enrollment.started_at = course_start
            enrollment.completed_at = None
        modules = Module.query.filter_by(course_id=course.id).order_by(Module.position.asc()).all()
        weeks_to_complete = 10 if sequence < 3 else 7
        # The first two demo courses were accelerated; the active Data Science
        # course has a slower weekly cadence over the learner's longer journey.
        days_per_week = 2 if sequence == 1 else (3 if sequence == 2 else 20)
        for module in modules[:weeks_to_complete]:
            for lesson in Lesson.query.filter_by(module_id=module.id).all():
                progress = LessonProgress.query.filter_by(student_id=student.id, lesson_id=lesson.id).first()
                lesson_done_at = course_start + timedelta(days=(module.position - 1) * days_per_week, hours=lesson.position)
                if not progress:
                    db.session.add(LessonProgress(student_id=student.id, lesson_id=lesson.id, is_complete=True,
                                                  completed_at=lesson_done_at))
                elif not progress.is_complete:
                    progress.is_complete = True
                    progress.completed_at = lesson_done_at
            completion = ModuleCompletion.query.filter_by(student_id=student.id, module_id=module.id).first()
            if not completion:
                db.session.add(ModuleCompletion(student_id=student.id, module_id=module.id,
                                                 completed_at=course_start + timedelta(days=module.position * days_per_week)))
    student.course_id = courses["Data Science"].id
    db.session.flush()

    # Attendance for the seven-month demo history. Sundays are treated as non-working days.
    if Attendance.query.filter_by(student_id=student.id).count() < 120:
        current = join_date
        day_index = 0
        while current <= today:
            if current.weekday() != 6:
                roll = rng.random()
                if roll < .80:
                    status = "Present"
                elif roll < .88:
                    status = "Late"
                elif roll < .93:
                    status = "Half Day"
                elif roll < .96:
                    status = "Excused"
                else:
                    status = "Absent"
                check_in = "08:44 AM" if status == "Present" else ("09:22 AM" if status == "Late" else "09:10 AM")
                check_out = "05:00 PM" if status in {"Present", "Late"} else ("01:30 PM" if status == "Half Day" else "")
                minutes = 390 if status == "Present" else (368 if status == "Late" else (240 if status == "Half Day" else 0))
                db.session.add(Attendance(
                    student_id=student.id, advisor_id=advisor.id, attendance_date=current,
                    status=status, check_in=check_in, check_out=check_out,
                    work_minutes=minutes, remarks="Demo biometric attendance record" if status != "Present" else "",
                    created_at=datetime.combine(current, datetime.min.time()) + timedelta(hours=18),
                ))
                day_index += 1
            current += timedelta(days=1)

    # Nineteen review reports with scores out of 10 in four categories.
    review_dates = [
        date(2026, 5, 11), date(2026, 5, 21), date(2026, 6, 5), date(2026, 6, 16), date(2026, 6, 26),
        date(2026, 7, 7), date(2026, 7, 15), date(2026, 7, 23), date(2026, 7, 30), date(2026, 8, 7),
        date(2026, 8, 19), date(2026, 9, 7), date(2026, 9, 22), date(2026, 9, 29), date(2026, 10, 3),
        date(2026, 10, 12), date(2026, 10, 24), date(2026, 11, 18), date(2026, 12, 10),
    ]
    score_sets = [
        (7.5, 7.5, 8.5, 8.5), (8, 8, 8, 9), (8.5, 8, 9, 8.5), (8, 8.5, 7.5, 8),
        (9, 8.5, 8, 7.5), (8.5, 8.5, 8.5, 8), (8, 8, 7, 7.5), (8, 9, 7, 8),
        (9, 9, 8, 8), (8.5, 8.5, 8, 8), (9, 9, 8.5, 9), (8, 8, 8, 8),
        (9, 8.5, 7, 7.5), (8.5, 8.5, 8.5, 8.5), (9, 8.5, 8, 8), (8.5, 8.5, 7.5, 8),
        (8, 8, 7.5, 8), (7.5, 7.5, 5.5, 6), (8, 8, 6, 6.1),
    ]
    remarks = [
        "Strong start. Improve consistency in Python practice.", "Good progress with loops and functions; explain logic more clearly.",
        "SQL fundamentals are improving. Practise joins without hints.", "Project structure is good; improve naming and documentation.",
        "Good EDA questions. Validate assumptions before plotting.", "Excellent task completion. Attendance should remain consistent.",
        "Need deeper understanding of statistics and probability.", "Communication is improving; keep reviewing missed topics.",
        "Strong review. Clear explanation of the Power BI dashboard.", "Good progress with Pandas. Practise groupby and merge.",
        "Very good technical performance. Continue solving problems independently.", "Solid work. Improve discipline around submission deadlines.",
        "Good project presentation. Document the data-cleaning decisions.", "Strong analysis and clear chart selection.",
        "Good use of validation. Check for data leakage before modelling.", "Model metrics are improving; explain why each metric matters.",
        "Good effort on the ML project. Review feature scaling.", "Attendance and follow-through need attention this week.",
        "Review published. Focus on attendance consistency and daily revision.",
    ]
    if Review.query.filter_by(student_id=student.id).count() < 19:
        existing_weeks = {review.week for review in Review.query.filter_by(student_id=student.id).all()}
        for index, (review_date, scores) in enumerate(zip(review_dates, score_sets), start=1):
            week = f"Week {index:02d}"
            if week in existing_weeks:
                continue
            db.session.add(Review(
                student_id=student.id, advisor_id=advisor.id, title=[
                    'Mathematics foundation review', 'Statistics and probability review', 'SQL fundamentals review',
                    'Python problem-solving review', 'Pandas data handling review', 'Exploratory data analysis project review',
                    'Power BI dashboard review', 'Communication and presentation review', 'Machine learning fundamentals review',
                    'Project documentation review', 'Data visualisation review', 'Statistical inference review',
                    'Feature engineering review', 'Model evaluation review', 'Clustering and segmentation review',
                    'Time-series forecasting review', 'API deployment project review', 'Weekly consistency review',
                    'Capstone progress review'
                ][index - 1],
                week=week, review_date=review_date, technical_score=scores[0], task_score=scores[1],
                attendance_score=scores[2], discipline_score=scores[3], remarks=remarks[index - 1], reviewer_feedback=_reviewer_feedback(index), reviewer_name=_reviewer_for(index, [
                    'Mathematics foundation review', 'Statistics and probability review', 'SQL fundamentals review',
                    'Python problem-solving review', 'Pandas data handling review', 'Exploratory data analysis project review',
                    'Power BI dashboard review', 'Communication and presentation review', 'Machine learning fundamentals review',
                    'Project documentation review', 'Data visualisation review', 'Statistical inference review',
                    'Feature engineering review', 'Model evaluation review', 'Clustering and segmentation review',
                    'Time-series forecasting review', 'API deployment project review', 'Weekly consistency review',
                    'Capstone progress review'
                ][index - 1])[0], reviewer_role=_reviewer_for(index, [
                    'Mathematics foundation review', 'Statistics and probability review', 'SQL fundamentals review',
                    'Python problem-solving review', 'Pandas data handling review', 'Exploratory data analysis project review',
                    'Power BI dashboard review', 'Communication and presentation review', 'Machine learning fundamentals review',
                    'Project documentation review', 'Data visualisation review', 'Statistical inference review',
                    'Feature engineering review', 'Model evaluation review', 'Clustering and segmentation review',
                    'Time-series forecasting review', 'API deployment project review', 'Weekly consistency review',
                    'Capstone progress review'
                ][index - 1])[1],
                created_at=datetime.combine(review_date, datetime.min.time()) + timedelta(hours=13),
            ))

    # 14 historical leave decisions plus two pending requests for advisor testing.
    if LeaveRequest.query.filter_by(student_id=student.id).count() < 12:
        leave_rows = [
            (date(2026, 5, 18), date(2026, 5, 18), "Casual", "Family commitment", "Approved"),
            (date(2026, 5, 29), date(2026, 5, 30), "Sick", "Fever and rest advised", "Approved"),
            (date(2026, 6, 12), date(2026, 6, 12), "Casual", "Personal work", "Approved"),
            (date(2026, 6, 24), date(2026, 6, 24), "Sick", "Medical appointment", "Approved"),
            (date(2026, 7, 10), date(2026, 7, 10), "Casual", "Family function", "Rejected"),
            (date(2026, 7, 27), date(2026, 7, 28), "Casual", "Travel outside district", "Approved"),
            (date(2026, 8, 14), date(2026, 8, 14), "Sick", "Not feeling well", "Approved"),
            (date(2026, 8, 31), date(2026, 8, 31), "Casual", "Personal work", "Approved"),
            (date(2026, 9, 11), date(2026, 9, 11), "Sick", "Requested without sufficient details", "Rejected"),
            (date(2026, 9, 25), date(2026, 9, 26), "Casual", "Family travel", "Approved"),
            (date(2026, 10, 16), date(2026, 10, 16), "Casual", "Personal appointment", "Approved"),
            (date(2026, 10, 30), date(2026, 10, 30), "Sick", "Seasonal illness", "Approved"),
            (date(2026, 11, 13), date(2026, 11, 13), "Casual", "Urgent personal work", "Rejected"),
            (date(2026, 11, 27), date(2026, 11, 27), "Casual", "Family commitment", "Approved"),
        ]
        for start, end, leave_type, description, status in leave_rows:
            db.session.add(LeaveRequest(student_id=student.id, advisor_id=advisor.id, start_date=start, end_date=end,
                                        leave_type=leave_type, description=description, status=status,
                                        advisor_note="Approved. Please catch up on missed topics." if status == "Approved" else "Please provide clearer details for the next request.",
                                        reviewed_at=datetime.combine(end, datetime.min.time()) + timedelta(days=1),
                                        created_at=datetime.combine(start - timedelta(days=3), datetime.min.time())))
        for days_ago, leave_type, description, start_offset in [
            (1, "Casual", "Need to attend a family appointment.", 8),
            (0, "Sick", "Not feeling well. Requesting one day to recover.", 2),
        ]:
            start = today + timedelta(days=start_offset)
            db.session.add(LeaveRequest(student_id=student.id, advisor_id=advisor.id, start_date=start,
                                        end_date=start, leave_type=leave_type, description=description,
                                        status="Pending", created_at=_india_now() - timedelta(days=days_ago)))

    # Task board with useful states so Kanban columns are not empty.
    task_specs = [
        ("Retail sales EDA", "Explore a retail sales dataset and write five evidence-based insights.", "Completed", 32, "https://github.com/AfhamAI/retail-sales-eda"),
        ("SQL joins challenge", "Answer ten reporting questions using joins, CTEs and aggregations.", "Completed", 27, "https://github.com/AfhamAI/sql-joins-practice"),
        ("Power BI business dashboard", "Create an interactive KPI dashboard with a clean star schema.", "Completed", 20, "https://github.com/AfhamAI/powerbi-dashboard"),
        ("Python data cleaning pipeline", "Build a repeatable cleaning script with validation checks.", "Completed", 14, "https://github.com/AfhamAI/data-cleaning-pipeline"),
        ("House price regression", "Train and evaluate a regression model. Explain MAE and RMSE.", "Submitted", 6, "https://github.com/AfhamAI/house-price-predictor"),
        ("Customer segmentation", "Compare K-Means and DBSCAN and explain the clusters.", "Submitted", 3, "https://github.com/AfhamAI/customer-segmentation"),
        ("Movie recommendation system", "Build a TF-IDF content recommender and explain similarity scores.", "In Progress", -2, ""),
        ("Time-series forecasting", "Inspect stationarity and build an ARIMA baseline.", "In Progress", 5, ""),
        ("Anomaly detection report", "Compare Isolation Forest and Local Outlier Factor.", "Pending", 4, ""),
        ("Model deployment API", "Create a FastAPI endpoint for a saved scikit-learn pipeline.", "Pending", 10, ""),
        ("Capstone problem statement", "Define target users, business problem and evaluation metric.", "Pending", 15, ""),
    ]
    if Task.query.filter_by(student_id=student.id).count() < 8:
        for title, description, status, offset, repo in task_specs:
            due = today + timedelta(days=offset)
            created = _india_now() - timedelta(days=max(2, 38 - offset))
            db.session.add(Task(student_id=student.id, advisor_id=advisor.id, title=title, description=description,
                                due_date=due, status=status, repository_url=repo,
                                submission_note="Please review the notebook and README." if repo else "",
                                advisor_feedback="Good structure and clear explanation. Add edge-case checks." if status == "Completed" else "",
                                created_at=created, submitted_at=created + timedelta(days=3) if status in {"Submitted", "Completed"} else None))

    # Fee ledger: ₹33,240 outstanding, plus a visible receipt history.
    if FeeRecord.query.filter_by(student_id=student.id).count() < 10:
        paid_records = [
            ("Admission fee", 2000, date(2026, 4, 11), "BG/26-27/0615"),
            ("Registration fee", 7000, date(2026, 4, 16), "BG/26-27/0616"),
            ("Course fee", 13600, date(2026, 4, 27), "BG/26-27/0694"),
            ("Training facility charge", 4000, date(2026, 4, 28), "BG/26-27/0741"),
            ("Course fee", 10620, date(2026, 6, 9), "BG/26-27/1989"),
            ("Training facility charge", 4000, date(2026, 6, 9), "BG/26-27/1990"),
            ("Course fee", 10620, date(2026, 7, 4), "BG/26-27/2732"),
            ("Training facility charge", 4000, date(2026, 7, 4), "BG/26-27/2733"),
            ("Course fee", 10620, date(2026, 8, 1), "BG/26-27/3685"),
            ("Training facility charge", 4000, date(2026, 8, 1), "BG/26-27/3686"),
            ("Course fee", 10620, date(2026, 8, 20), "BG/26-27/4460"),
            ("Training facility charge", 4000, date(2026, 8, 20), "BG/26-27/4461"),
            ("Course fee", 10620, date(2026, 10, 3), "BG/26-27/5761"),
            ("Training facility charge", 4000, date(2026, 10, 3), "BG/26-27/5762"),
            ("Course fee", 10620, date(2026, 11, 10), "BG/26-27/7302"),
            ("Training facility charge", 4000, date(2026, 11, 10), "BG/26-27/7303"),
        ]
        for label, amount, paid_date, receipt in paid_records:
            db.session.add(FeeRecord(student_id=student.id, advisor_id=advisor.id, label=label,
                                     amount=Decimal(str(amount)), due_date=paid_date, status="Paid",
                                     receipt_number=receipt, paid_at=datetime.combine(paid_date, datetime.min.time()) + timedelta(hours=11)))
        pending_records = [
            ("Single Comprehensive Course", 10620, date(2026, 12, 3), 500),
            ("Training Facility Charge", 4000, date(2026, 12, 3), 500),
            ("Single Comprehensive Course", 10620, date(2027, 1, 3), 0),
            ("Training Facility Charge", 4000, date(2027, 1, 3), 0),
            ("Training Facility Charge", 4000, date(2027, 2, 3), 0),
        ]
        for label, amount, due, fine in pending_records:
            db.session.add(FeeRecord(student_id=student.id, advisor_id=advisor.id, label=label,
                                     amount=Decimal(str(amount)), fine=Decimal(str(fine)), due_date=due, status="Pending"))

    # 46 soft-skill sessions, matching the source portal's sample scale: 18 present / 28 absent.
    if SoftSkillSession.query.filter_by(advisor_id=advisor.id).count() < 40:
        trainers = ["Fathima Rishana", "Shamna Nasreen", "Amitha C.G.", "Rohan N Devasia"]
        session_titles = ["Communication skills", "Professional email writing", "Group discussion", "Interview readiness",
                          "Presentation skills", "Workplace etiquette", "Problem solving", "Resume workshop"]
        for index in range(46):
            session_date = join_date + timedelta(days=index * 5)
            session = SoftSkillSession(advisor_id=advisor.id, title=session_titles[index % len(session_titles)],
                                       category=["Communication", "Career readiness", "Teamwork", "Professional skills"][index % 4],
                                       starts_at=datetime.combine(session_date, datetime.min.time()) + timedelta(hours=10),
                                       location="Bridgeon · Kakkanchery", trainer=trainers[index % len(trainers)])
            db.session.add(session)
            db.session.flush()
            db.session.add(SoftSkillAttendance(session_id=session.id, student_id=student.id,
                                               status="Present" if index < 18 else "Absent",
                                               remarks="Participated in the activity" if index < 18 else "Demo attendance record"))

    # Feedback, comments and notifications for a full-looking sample portal.
    if FeedbackAssignment.query.filter_by(student_id=student.id).count() < 3:
        feedback_specs = [
            ("Weekly self-assessment · Week 17", "What did you learn this week? What blocked you?", "Completed", "I completed clustering practice and compared K-Means with DBSCAN."),
            ("Project reflection · EDA", "Reflect on your data cleaning choices and strongest insights.", "Completed", "The most important step was validating missing values before visualisation."),
            ("Communication self-check", "Rate your clarity, listening and participation in team discussions.", "Pending", ""),
            ("Career readiness checklist", "Review your resume, GitHub and LinkedIn profile.", "Pending", ""),
        ]
        for index, (title, description, status, response) in enumerate(feedback_specs):
            db.session.add(FeedbackAssignment(student_id=student.id, advisor_id=advisor.id, title=title,
                                             description=description, due_date=today + timedelta(days=index * 3 - 2),
                                             status=status, response=response,
                                             submitted_at=_india_now() - timedelta(days=6 - index) if status == "Completed" else None))

    if Comment.query.filter_by(student_id=student.id).count() < 5:
        messages = [
            (advisor.id, "Hi Afham, your EDA project is moving in the right direction. Add a short section explaining the data quality checks."),
            (student.id, "I have updated the notebook and pushed the revised version to GitHub."),
            (advisor.id, "Good. For the next review, be ready to explain why you selected each evaluation metric."),
            (student.id, "Understood. I will prepare a quick comparison of MAE, RMSE and R²."),
            (advisor.id, "Your next review is scheduled for 21 December. Bring the anomaly detection results."),
        ]
        for index, (sender, message) in enumerate(messages):
            db.session.add(Comment(student_id=student.id, advisor_id=advisor.id, sender_id=sender,
                                   message=message, created_at=datetime.utcnow() - timedelta(days=10 - index * 2)))

    existing_notifications = Notification.query.filter_by(user_id=student.id).count()
    if existing_notifications < 10:
        notification_specs = [
            ("Review score updated", "Your Week 19 review report has been published.", 1, False),
            ("New task assigned", "Anomaly detection report is ready in your task board.", 2, False),
            ("Leave request pending", "Athira will review your upcoming leave request.", 0, False),
            ("Course progress", "Week 8 is now unlocked. Continue your Data Science syllabus.", 5, True),
            ("Task feedback received", "Your customer segmentation submission has been reviewed.", 8, True),
            ("Soft-skill session", "Communication skills session attendance has been updated.", 12, True),
            ("Fee reminder", "A fee instalment is pending. View the fee ledger for details.", 15, True),
            ("Review scheduled", "Your next weekly review is scheduled for 21 Dec 2026.", 18, True),
            ("Welcome to Bridgeon", "Your demo learning account is ready.", 35, True),
        ]
        for title, message, days_ago, read in notification_specs:
            _add_notification(student.id, title, message, days_ago, read)

    # Advisor receives actionable queue items as well.
    if Notification.query.filter_by(user_id=advisor.id).count() < 4:
        _add_notification(advisor.id, "New leave request", "Afham has submitted a leave request for review.", 0, False)
        _add_notification(advisor.id, "Task submitted", "Afham submitted the House price regression project.", 4, False)
        _add_notification(advisor.id, "Student progress", "Afham has completed Week 7 of Data Science.", 6, True)
        _add_notification(advisor.id, "Upcoming review", "Afham's next review is scheduled for 21 December.", 8, True)


def seed_demo_data(include_demo=True):
    """Create the default admin/course catalogue and optionally seed test accounts."""
    db.create_all()
    if not User.query.filter_by(role="admin").first():
        admin = User(
            name=os.getenv("ADMIN_NAME", "Bridgeon Administrator"),
            email=os.getenv("ADMIN_EMAIL", "admin@bridgeon.local").lower(),
            role="admin", must_change_password=True,
        )
        admin.set_password(os.getenv("ADMIN_PASSWORD", "Bridgeon@Admin123!"))
        db.session.add(admin)
        db.session.flush()
    courses = _seed_courses()
    if not include_demo:
        db.session.commit()
        return

    advisor = _create_user(
        "Athira Santhosh", DEMO_ADVISOR_EMAIL, DEMO_ADVISOR_PASSWORD, "advisor",
        must_change_password=False, batch="Advisor team", branch="Kakkanchery",
    )
    student = _create_user(
        "Afham", DEMO_STUDENT_EMAIL, DEMO_STUDENT_PASSWORD, "student",
        must_change_password=False, advisor_id=advisor.id, course_id=courses["Data Science"].id,
        batch="C72", branch="Kakkanchery",
    )

    # Three requested demo students belong to Athira's advisor roster. Each has a distinct
    # profile, assigned course, syllabus state, attendance pattern and demo history.
    peer_profiles = [
        {
            'name': 'Irfan', 'email': DEMO_STUDENTS[0][1], 'password': DEMO_STUDENTS[0][2],
            'course': 'Data Science', 'joined': date(2026, 5, 28), 'join_hour': 8,
            'batch': 'DS-26A', 'phone': '+91 90741 11021', 'branch': 'Kakkanchery',
            'qualification': 'Higher Secondary · Computer Science', 'guardian': 'Abdul Rahman',
            'guardian_phone': '+91 90741 21021', 'address': 'Perinthalmanna, Malappuram, Kerala',
            'github': 'irfan-builds', 'linkedin': 'in/irfan-data-track', 'leetcode': 'irfan_logic',
            'weeks': 5, 'present_rate': 0.87, 'seed': 19, 'review_count': 9, 'review_gap': 18,
            'reviewer_offset': 1, 'score_base': 7.8, 'score_offsets': [0.3, 0.1, -0.2, 0.2],
            'review_hour': 11,
            'review_titles': ['Python problem-solving review', 'Pandas data cleaning review', 'SQL joins assessment', 'Exploratory analysis review'],
            'review_feedback': ['Your notebook is readable and your transformations are reproducible. Next, explain the decisions behind missing-value treatment.', 'Good progress with Pandas. Practise merging multiple tables and validate row counts after each join.', 'Your analysis is clear. Add business context to the charts and make the final recommendations more actionable.'],
            'review_remarks': ['Good progress; keep the notebook organised.', 'Improve explanations and add edge-case checks.'],
            'leave_samples': [(date(2026,7,6),date(2026,7,6),'Casual','Family function','Approved'),(date(2026,9,14),date(2026,9,15),'Sick','Seasonal fever','Approved'),(date(2026,11,4),date(2026,11,4),'Casual','Personal appointment','Rejected')],
            'pending_offset': 5, 'pending_type': 'Casual', 'pending_reason': 'Requesting a day for a family commitment.',
            'tasks': [('Sales dataset EDA','Analyse a sales dataset and present three key findings.','Completed',-5,'https://github.com/irfan-builds/sales-eda'),('SQL joins worksheet','Solve multi-table reporting questions with joins.','Completed',-2,'https://github.com/irfan-builds/sql-practice'),('Customer churn exploration','Inspect churn drivers and prepare visual summaries.','Submitted',3,'https://github.com/irfan-builds/churn-analysis'),('Regression comparison','Compare Linear Regression and Random Forest.','In Progress',8,''),('Model documentation','Document the training workflow and evaluation.','Pending',12,'')],
            'receipt_prefix': 'IRF', 'fees': [('Registration fee',3500,date(2026,5,20),'Paid',0),('Course instalment 1',9800,date(2026,6,5),'Paid',0),('Course instalment 2',9800,date(2026,8,5),'Paid',0),('Course instalment 3',9800,date(2026,10,5),'Pending',350),('Lab and facility fee',2200,date(2026,12,5),'Pending',0)],
            'soft_cycle': 5, 'soft_present': 3,
            'feedback': [('Weekly reflection · EDA','What did you learn from the sales dataset?','Completed','I found that region and product category explained most of the revenue variation.'),('Code quality checklist','Review readability, naming and test coverage.','Pending','')],
            'messages': [('advisor','Hi Irfan, I reviewed your churn notebook. Please add a short explanation of how you handled missing values.'),('student','I have added the cleaning notes and checked the row counts after each transformation.'),('advisor','Good update. For the next review, explain why you selected those visualisations.'),('student','I will prepare a short walkthrough before Friday.')],
            'notifications': [('Review published','Your SQL joins review is available.',2,False),('Task feedback received','Your churn analysis was reviewed.',4,True),('Fee reminder','One course instalment is pending.',1,False)],
        },
        {
            'name': 'Nihal KP', 'email': DEMO_STUDENTS[1][1], 'password': DEMO_STUDENTS[1][2],
            'course': 'Data Science AI/ML 2.0', 'joined': date(2026, 4, 30), 'join_hour': 9,
            'batch': 'AIML-26B', 'phone': '+91 98472 22032', 'branch': 'Kakkanchery',
            'qualification': 'Higher Secondary · Science', 'guardian': 'Shihab KP',
            'guardian_phone': '+91 98472 32032', 'address': 'Kondotty, Malappuram, Kerala',
            'github': 'nihal-kp-labs', 'linkedin': 'in/nihal-kp-analytics', 'leetcode': 'nihal_arrays',
            'weeks': 8, 'present_rate': 0.79, 'seed': 37, 'review_count': 12, 'review_gap': 15,
            'reviewer_offset': 2, 'score_base': 8.2, 'score_offsets': [0.4, 0.2, -0.4, 0.1],
            'review_hour': 14,
            'review_titles': ['Mathematics foundation review', 'Probability and statistics review', 'SQL advanced assessment', 'Power BI dashboard review'],
            'review_feedback': ['You understand the algebraic steps. Work on explaining the reasoning behind each transformation rather than jumping to the answer.', 'Your probability answers are accurate. Revisit conditional probability and describe the sample space before applying formulas.', 'Your dashboard communicates the KPIs well. Improve the DAX measure names and document filter behaviour.'],
            'review_remarks': ['Strong technical understanding; improve consistency.', 'Great presentation. Rework the written interpretation.'],
            'leave_samples': [(date(2026,6,18),date(2026,6,18),'Sick','Migraine and rest','Approved'),(date(2026,8,7),date(2026,8,8),'Casual','Travel for a family event','Approved'),(date(2026,10,21),date(2026,10,21),'Casual','Personal work','Rejected'),(date(2026,11,23),date(2026,11,23),'Sick','Medical check-up','Approved')],
            'pending_offset': 8, 'pending_type': 'Sick', 'pending_reason': 'Requesting a medical appointment day.',
            'tasks': [('FastAPI CRUD service','Build a small validated CRUD API using FastAPI.','Completed',-7,'https://github.com/nihal-kp-labs/fastapi-crud'),('SQL window functions','Use rank and window aggregates for reporting.','Completed',-3,'https://github.com/nihal-kp-labs/sql-window-functions'),('Power BI sales dashboard','Create a star schema and interactive KPI report.','Submitted',2,'https://github.com/nihal-kp-labs/powerbi-report'),('Hypothesis testing worksheet','Interpret p-values and confidence intervals.','In Progress',6,''),('Mini ML model','Train and evaluate a classification baseline.','Pending',11,'')],
            'receipt_prefix': 'NHL', 'fees': [('Admission and registration',6000,date(2026,4,23),'Paid',0),('AI/ML instalment 1',11200,date(2026,5,10),'Paid',0),('AI/ML instalment 2',11200,date(2026,7,10),'Paid',0),('AI/ML instalment 3',11200,date(2026,9,10),'Paid',0),('AI/ML instalment 4',11200,date(2026,11,10),'Pending',700)],
            'soft_cycle': 6, 'soft_present': 4,
            'feedback': [('Probability self-check','Which probability concept was hardest this week?','Completed','Conditional probability took the most practice. Drawing tree diagrams helped me understand it.'),('Dashboard reflection','Explain how your chosen KPIs support a decision.','Completed','The region-wise revenue and monthly growth measures show where sales teams should focus.'),('Presentation practice','Prepare a two-minute project introduction.','Pending','')],
            'messages': [('student','Ma’am, I have completed the dashboard and uploaded the report link.'),('advisor','Thanks Nihal. The review will be handled by the analytics reviewer. Please add a short note about the data model.'),('student','I have added the relationships and a page explaining the DAX measures.'),('advisor','Good. Keep the measure names consistent across the report.')],
            'notifications': [('New review report','Your mathematics review report has been published.',1,False),('Course progress','Week 9 will unlock after the current weekly review.',3,True),('Leave request pending','Your medical appointment leave is awaiting a decision.',0,False)],
        },
        {
            'name': 'Farzan', 'email': DEMO_STUDENTS[2][1], 'password': DEMO_STUDENTS[2][2],
            'course': 'Foundation Course', 'joined': date(2026, 7, 6), 'join_hour': 10,
            'batch': 'FDN-26C', 'phone': '+91 94961 33043', 'branch': 'Kakkanchery',
            'qualification': 'Higher Secondary · Commerce', 'guardian': 'Basheer P.',
            'guardian_phone': '+91 94961 43043', 'address': 'Tirur, Malappuram, Kerala',
            'github': 'farzan-works', 'linkedin': 'in/farzan-web-journey', 'leetcode': 'farzan_codes',
            'weeks': 4, 'present_rate': 0.91, 'seed': 53, 'review_count': 6, 'review_gap': 20,
            'reviewer_offset': 3, 'score_base': 7.2, 'score_offsets': [0.2, 0.3, 0.5, 0.4],
            'review_hour': 10,
            'review_titles': ['HTML structure and accessibility review', 'CSS layout practical review', 'JavaScript fundamentals review', 'Git workflow assessment'],
            'review_feedback': ['Your semantic HTML structure is clear. Add labels to every form control and check keyboard navigation.', 'You have a good eye for spacing. Practise Flexbox and Grid with a smaller layout before making the full page responsive.', 'Your JavaScript works. Improve variable naming and separate repeated logic into functions.'],
            'review_remarks': ['Good effort. Continue with daily practice.', 'Excellent consistency. Work on independent debugging.'],
            'leave_samples': [(date(2026,8,3),date(2026,8,3),'Casual','Family event','Approved'),(date(2026,9,17),date(2026,9,18),'Sick','Cold and fever','Approved'),(date(2026,11,12),date(2026,11,12),'Casual','Personal appointment','Rejected')],
            'pending_offset': 4, 'pending_type': 'Casual', 'pending_reason': 'Need to attend an appointment outside the campus.',
            'tasks': [('Responsive profile page','Create a responsive personal profile using HTML and CSS.','Completed',-4,'https://github.com/farzan-works/profile-page'),('CSS component collection','Build buttons, cards, forms and navigation components.','Submitted',2,'https://github.com/farzan-works/ui-components'),('JavaScript quiz app','Build a small quiz with score tracking.','In Progress',7,''),('Git and GitHub practice','Create branches and document a pull request.','Pending',12,'')],
            'receipt_prefix': 'FRZ', 'fees': [('Registration fee',2500,date(2026,7,2),'Paid',0),('Foundation instalment 1',8500,date(2026,8,2),'Paid',0),('Foundation instalment 2',8500,date(2026,10,2),'Pending',250),('Materials fee',1800,date(2026,12,2),'Pending',0)],
            'soft_cycle': 4, 'soft_present': 3,
            'feedback': [('Weekly learning note','What did you build with HTML and CSS?','Completed','I made a profile page and tested it at mobile and desktop widths.'),('Debugging reflection','Describe one JavaScript bug and how you fixed it.','Pending','')],
            'messages': [('advisor','Hi Farzan, your profile page is a good start. Please check the mobile navigation at 360px width.'),('student','I adjusted the menu and made the cards stack on smaller screens.'),('advisor','Nice improvement. Next focus on JavaScript events and form validation.'),('student','I will finish the quiz app this week.')],
            'notifications': [('Task submission received','Your CSS component collection is ready for review.',2,False),('Course progress','You completed the fourth foundation week.',5,True),('Leave request pending','Your upcoming leave request is awaiting Athira’s review.',0,False)],
        },
    ]

    peers = []
    for profile in peer_profiles:
        peer = _user_by_email(profile['email'])
        if not peer:
            peer = _create_user(profile['name'], profile['email'], profile['password'], 'student',
                                must_change_password=False, advisor_id=advisor.id, course_id=courses[profile['course']].id)
        peer.name = profile['name']
        peer.role = 'student'
        peer.advisor_id = advisor.id
        peer.course_id = courses[profile['course']].id
        peer.is_active = True
        peer.set_password(profile['password'])
        if peer.demo_seed_version < 3:
            _clear_peer_demo_history(peer)
            _seed_peer_history(peer, advisor, courses, profile)
        peers.append(peer)

    demo_peers = list(peers)
    _seed_student_history(student, advisor, courses, demo_peers)
    # Attach the peer accounts to the advisor's independently seeded soft-skill sessions.
    sessions = SoftSkillSession.query.filter_by(advisor_id=advisor.id).order_by(SoftSkillSession.starts_at.asc()).all()
    for peer_index, peer in enumerate(peers):
        peer_profile_seed = [19, 37, 53][peer_index]
        for session_index, session in enumerate(sessions):
            if not SoftSkillAttendance.query.filter_by(session_id=session.id, student_id=peer.id).first():
                present = ((session_index + peer_profile_seed) % (4 + peer_index)) < (2 + (peer_index % 2))
                db.session.add(SoftSkillAttendance(
                    session_id=session.id, student_id=peer.id,
                    status='Present' if present else 'Absent',
                    remarks='Participated in the group exercise.' if present else 'Marked absent in the demo register.',
                ))
    # Keep Afham's existing personal data while ensuring reviews show their actual subject reviewers.
    # Backfill reviewer notes for records created by an earlier demo build.
    for review in Review.query.all():
        try:
            number = int(review.week.replace("Week ", ""))
        except (AttributeError, ValueError):
            number = review.id or 1
        if not review.reviewer_feedback:
            review.reviewer_feedback = _reviewer_feedback(number)
        if not review.reviewer_name or review.reviewer_name == "Subject Reviewer" or review.reviewer_name == advisor.name:
            review.reviewer_name, review.reviewer_role = _reviewer_for(number, review.title)
    _seed_kpi_directory(courses)
    if not ScheduledReview.query.filter_by(student_id=student.id).first():
        db.session.add(ScheduledReview(
            student_id=student.id,
            advisor_id=advisor.id,
            title="Unsupervised Learning Project",
            week="Week 20",
            scheduled_date=date(2026, 12, 21),
            reviewer_name="Anjali Nair",
            reviewer_role="Python & Data Science",
            notes="Present clustering pipeline, silhouette evaluation, and business takeaways.",
            status="Scheduled",
        ))
    db.session.commit()


def _seed_kpi_directory(courses):
    """Import Advisors and Interns/Students from the KPI dataset into LMS User accounts (idempotent)."""
    import json
    import re
    from pathlib import Path
    from werkzeug.security import generate_password_hash

    data_js = Path(__file__).resolve().parent / "static" / "admin_kpi" / "assets" / "data.js"
    if not data_js.exists():
        return
    try:
        raw = data_js.read_text(encoding="utf-8")
        data = json.loads(raw.split("window.__DATA__=", 1)[1].rstrip(";\r\n "))
    except Exception:
        return

    existing_emails = {e[0].lower() for e in db.session.query(User.email).all()}
    shared_hash = generate_password_hash("Bridgeon@2026!")

    tl_cols = data["DIM_TeamLead"]["cols"]
    tl_names = {dict(zip(tl_cols, r))["TeamLead_ID"]: dict(zip(tl_cols, r))["TeamLead_Name"] for r in data["DIM_TeamLead"]["rows"]}

    adv_cols = data["DIM_Advisor"]["cols"]
    adv_by_kpi_id = {}
    existing_advisors = {u.email.lower(): u for u in User.query.filter_by(role="advisor").all()}

    def _slug(text):
        s = re.sub(r"[^a-z0-9]+", ".", (text or "").lower()).strip(".")
        return s or "user"

    for row in data["DIM_Advisor"]["rows"]:
        a = dict(zip(adv_cols, row))
        aid = a["Advisor_ID"]
        email = f"{_slug(a['Advisor_Name'])}.{aid.lower()}@bridgeon.local"
        if email in existing_advisors:
            adv_by_kpi_id[aid] = existing_advisors[email]
            continue
        if email in existing_emails:
            continue
        u = User(
            name=a["Advisor_Name"],
            email=email,
            password_hash=shared_hash,
            role="advisor",
            is_active=bool(a.get("Active", True)),
            must_change_password=False,
            batch="Advisor team",
            branch=tl_names.get(a.get("TeamLead_ID"), "Kakkanchery"),
            demo_seed_version=2,
        )
        db.session.add(u)
        db.session.flush()
        existing_emails.add(email)
        existing_advisors[email] = u
        adv_by_kpi_id[aid] = u

    course_list = [courses.get("Data Science"), courses.get("Data Science AI/ML 2.0"), courses.get("Foundation Course")]
    course_list = [c for c in course_list if c is not None]
    int_cols = data["DIM_Intern"]["cols"]

    added_students = []
    for idx, row in enumerate(data["DIM_Intern"]["rows"]):
        it = dict(zip(int_cols, row))
        iid = it["Intern_ID"]
        email = f"{_slug(it['Intern_Name'])}.{iid.lower()}@bridgeon.local"
        if email in existing_emails:
            continue
        adv_user = adv_by_kpi_id.get(it.get("Advisor_ID"))
        crs = course_list[idx % len(course_list)] if course_list else None
        u = User(
            name=it["Intern_Name"],
            email=email,
            password_hash=shared_hash,
            role="student",
            is_active=bool(it.get("Active", True)),
            must_change_password=False,
            advisor_id=adv_user.id if adv_user else None,
            course_id=crs.id if crs else None,
            batch=str(it.get("Batch") or ""),
            branch=str(it.get("Work_Mode") or "Offline"),
            demo_seed_version=2,
        )
        db.session.add(u)
        existing_emails.add(email)
        added_students.append((u, crs))

    if added_students:
        db.session.flush()
        for u, crs in added_students:
            if crs:
                db.session.add(CourseEnrollment(student_id=u.id, course_id=crs.id, sequence=1, status="In Progress"))
