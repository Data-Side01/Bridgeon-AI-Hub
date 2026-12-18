import os
from zoneinfo import ZoneInfo
import secrets
import smtplib
import random
from datetime import datetime, date, timedelta
from decimal import Decimal
from email.message import EmailMessage
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, abort, send_from_directory, jsonify
from flask_login import current_user, login_user, logout_user, login_required
from flask_wtf.csrf import CSRFError
from werkzeug.utils import secure_filename

from extensions import db, login_manager, csrf
from models import (
    User, Course, Module, Lesson, Attendance, LeaveRequest, Task, Review,
    FeedbackAssignment, SoftSkillSession, SoftSkillAttendance, FeeRecord,
    Notification, Comment, LessonProgress, CourseEnrollment, ModuleCompletion,
    ScheduledReview, MorningSession,
)

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / 'instance' / 'uploads'
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__, instance_relative_config=True)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-only-change-this-secret-before-deploying')
app.config['DEMO_MODE'] = os.getenv('SEED_DEMO_DATA', 'true').lower() in {'1', 'true', 'yes', 'on'}
database_url = os.getenv('DATABASE_URL', 'sqlite:///bridgeon.db')
if database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql+psycopg://', 1)
elif database_url.startswith('postgresql://'):
    database_url = database_url.replace('postgresql://', 'postgresql+psycopg://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = str(UPLOAD_DIR)
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.getenv('COOKIE_SECURE', 'false').lower() == 'true'

# Restrict browser uploads to documents and common images.
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'doc', 'docx'}


db.init_app(app)
login_manager.init_app(app)
csrf.init_app(app)
login_manager.login_view = 'home'
login_manager.login_message = 'Please sign in to continue.'
login_manager.login_message_category = 'warning'


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def notify(user_id, title, message):
    if user_id:
        db.session.add(Notification(user_id=user_id, title=title, message=message))


def send_invite_email(email, name, password, role):
    """Send credentials only when SMTP environment variables are configured."""
    host = os.getenv('MAIL_SERVER', '').strip()
    if not host:
        return False
    message = EmailMessage()
    message['Subject'] = 'Your Bridgeon Portal account'
    message['From'] = os.getenv('MAIL_FROM', 'Bridgeon Portal <noreply@example.com>')
    message['To'] = email
    message.set_content(
        f"Hello {name},\n\nYour {role} account has been created.\n"
        f"Login email: {email}\nTemporary password: {password}\n\n"
        "Sign in using the correct portal option and change your password after your first login.\n"
        "Please do not share your password."
    )
    port = int(os.getenv('MAIL_PORT', '587'))
    with smtplib.SMTP(host, port, timeout=15) as server:
        if os.getenv('MAIL_USE_TLS', 'true').lower() == 'true':
            server.starttls()
        username = os.getenv('MAIL_USERNAME', '')
        mail_password = os.getenv('MAIL_PASSWORD', '')
        if username:
            server.login(username, mail_password)
        server.send_message(message)
    return True


def save_upload(file_storage, prefix):
    if not file_storage or not file_storage.filename:
        return ''
    original = secure_filename(file_storage.filename)
    extension = original.rsplit('.', 1)[-1].lower() if '.' in original else ''
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError('Upload a PDF, image, DOC or DOCX file.')
    filename = f'{prefix}_{secrets.token_hex(12)}.{extension}'
    file_storage.save(UPLOAD_DIR / filename)
    return filename


def parse_date(value, label='date'):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f'Choose a valid {label}.')


def india_today():
    return datetime.now(ZoneInfo('Asia/Kolkata')).date()


def format_ist_datetime(value, date_format='%d %b · %I:%M %p'):
    if not value:
        return ''
    if value.tzinfo is None:
        from datetime import timezone
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(ZoneInfo('Asia/Kolkata')).strftime(date_format)


def selected_leave_dates(leave):
    if getattr(leave, 'selected_dates', ''):
        result = []
        for value in leave.selected_dates.split(','):
            try:
                result.append(date.fromisoformat(value.strip()))
            except ValueError:
                continue
        if result:
            return sorted(set(result))
    current = leave.start_date
    result = []
    while current <= leave.end_date:
        result.append(current)
        current += timedelta(days=1)
    return result


def format_leave_dates(leave):
    days = selected_leave_dates(leave)
    if not days:
        return 'Dates not specified'
    if len(days) == 1:
        return days[0].strftime('%d %b %Y')
    consecutive = all((days[index] - days[index - 1]).days == 1 for index in range(1, len(days)))
    if consecutive:
        return f'{days[0]:%d %b} – {days[-1]:%d %b %Y} · {len(days)} days'
    labels = [day.strftime('%d %b') for day in days[:8]]
    if len(days) > 8:
        labels.append(f'+{len(days) - 8} more')
    return ', '.join(labels) + f' · {days[-1].year}'


REVIEWERS = [
    ('Roy Menon', 'Mathematics & Statistics Reviewer'),
    ('Anjali Nair', 'Python & Data Science Reviewer'),
    ('Naveen Kumar', 'SQL & Analytics Reviewer'),
    ('Meera Thomas', 'Communication & Soft Skills Reviewer'),
    ('Joseph Mathew', 'Project & Capstone Reviewer'),
    ('Arjun Varma', 'Frontend & Web Development Reviewer'),
]


def assigned_students(advisor_id):
    return User.query.filter_by(role='student', advisor_id=advisor_id).order_by(User.name.asc()).all()


def student_in_scope(student_id, actor=None):
    actor = actor or current_user
    student = db.session.get(User, int(student_id)) if str(student_id).isdigit() else None
    if not student or student.role != 'student':
        return None
    if actor.role == 'admin' or (actor.role == 'advisor' and student.advisor_id == actor.id):
        return student
    return None


def require_role(*roles):
    def decorator(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role not in roles:
                abort(403)
            return function(*args, **kwargs)
        return wrapper
    return decorator


def simulated_presence(student, current=None):
    """Deterministic demo-only campus presence; it never creates real login sessions."""
    current = current or datetime.now(ZoneInfo("Asia/Kolkata"))
    today = current.date()
    if today.weekday() == 6:
        return {"student": student, "state": "Weekend", "check_in": "—", "check_out": "—", "since": "", "demo": True}
    start = current.replace(hour=9, minute=0, second=0, microsecond=0)
    check_in = current.replace(hour=8, minute=44, second=0, microsecond=0)
    break_start = current.replace(hour=13, minute=0, second=0, microsecond=0)
    break_end = current.replace(hour=14, minute=30, second=0, microsecond=0)
    finish = current.replace(hour=17, minute=0, second=0, microsecond=0)
    if current < check_in:
        state, since = "Not checked in", "Expected at 08:44 AM"
    elif current < start:
        state, since = "Early arrival", "Checked in at 08:44 AM"
    elif current < break_start:
        state, since = "On campus", "Checked in at 08:44 AM"
    elif current < break_end:
        state, since = "On break", "Break · 01:00–02:30 PM"
    elif current < finish:
        state, since = "On campus", "Returned at 02:30 PM"
    else:
        state, since = "Checked out", "Checked out at 05:00 PM"
    return {"student": student, "state": state, "check_in": "08:44 AM" if current >= check_in else "—",
            "check_out": "05:00 PM" if current >= finish else "—", "since": since, "demo": True}


def student_live_tracking_data(student, current=None):
    """Real-time IST daily campus shift, study hours, and break tracker (09:00-17:00, 1h30m break 13:00-14:30)."""
    current = current or datetime.now(ZoneInfo("Asia/Kolkata"))
    pres = simulated_presence(student, current)
    today = current.date()
    att = Attendance.query.filter_by(student_id=student.id, attendance_date=today).first()
    if today.weekday() == 6:
        return {
            "date": today.isoformat(), "time_ist": current.strftime("%I:%M %p IST"),
            "weekday": today.strftime("%A"), "state": "Weekend (Sunday Off)",
            "is_weekend": True, "check_in": "—", "expected_checkout": "—",
            "shift_window": "09:00 AM – 05:00 PM (Mon–Sat)",
            "break_window": "01:00 PM – 02:30 PM (1 hr 30 min)",
            "study_target_minutes": 390, "study_completed_minutes": 0, "study_remaining_minutes": 0,
            "break_total_minutes": 90, "break_used_minutes": 0, "break_remaining_minutes": 0,
            "until_checkout_minutes": 0, "attendance_today": att.status if att else None,
        }
    s1_start = current.replace(hour=9, minute=0, second=0, microsecond=0)
    s1_end = current.replace(hour=13, minute=0, second=0, microsecond=0)
    brk_start = s1_end
    brk_end = current.replace(hour=14, minute=30, second=0, microsecond=0)
    s2_start = brk_end
    s2_end = current.replace(hour=17, minute=0, second=0, microsecond=0)

    def _overlap_mins(a_start, a_end, cur):
        if cur <= a_start:
            return 0
        end = min(cur, a_end)
        return max(0, int((end - a_start).total_seconds() // 60))

    study_done = _overlap_mins(s1_start, s1_end, current) + _overlap_mins(s2_start, s2_end, current)
    study_target = 390  # 6h 30m (4h morning + 2h 30m afternoon)
    study_left = max(0, study_target - study_done)
    break_used = _overlap_mins(brk_start, brk_end, current)
    break_left = max(0, 90 - break_used)
    until_out = max(0, int((s2_end - current).total_seconds() // 60)) if current < s2_end else 0
    return {
        "date": today.isoformat(), "time_ist": current.strftime("%I:%M %p IST"),
        "weekday": today.strftime("%A"), "state": pres["state"], "since": pres["since"],
        "is_weekend": False, "check_in": pres["check_in"], "expected_checkout": "05:00 PM",
        "shift_window": "09:00 AM – 05:00 PM",
        "break_window": "01:00 PM – 02:30 PM (1 hr 30 min)",
        "study_target_minutes": study_target,
        "study_completed_minutes": study_done,
        "study_remaining_minutes": study_left,
        "break_total_minutes": 90,
        "break_used_minutes": break_used,
        "break_remaining_minutes": break_left,
        "until_checkout_minutes": until_out,
        "attendance_today": att.status if att else None,
    }


@app.context_processor
def inject_globals():
    if current_user.is_authenticated:
        unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    else:
        unread_count = 0
    return {'unread_count': unread_count, 'now': datetime.now(ZoneInfo('Asia/Kolkata')), 'demo_mode': app.config['DEMO_MODE'], 'get_user': lambda user_id: db.session.get(User, user_id), 'get_course': lambda course_id: db.session.get(Course, course_id), 'get_module': lambda module_id: db.session.get(Module, module_id), 'get_session': lambda session_id: db.session.get(SoftSkillSession, session_id), 'advisor_student_count': lambda advisor_id: User.query.filter_by(role='student', advisor_id=advisor_id).count(), 'format_leave_dates': format_leave_dates, 'format_ist_datetime': format_ist_datetime}


@app.route('/health')
def health():
    return {'status': 'ok', 'service': 'bridgeon-portal'}, 200


@app.route('/')
def home():
    if current_user.is_authenticated:
        return redirect(url_for('portal', role=current_user.role, page='dashboard'))
    return render_template('home.html')


@app.route('/login/<role>', methods=['GET', 'POST'])
def login(role):
    if role not in {'student', 'advisor', 'admin'}:
        abort(404)
    if current_user.is_authenticated:
        return redirect(url_for('portal', role=current_user.role, page='dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = User.query.filter_by(email=email, role=role).first()
        if not user or not user.check_password(password):
            flash('The email or password is incorrect for this portal.', 'error')
        elif not user.is_active:
            flash('This account is currently disabled. Contact the administrator.', 'error')
        else:
            login_user(user, remember=bool(request.form.get('remember')))
            flash(f'Welcome back, {user.name.split()[0]}.', 'success')
            return redirect(url_for('portal', role=role, page='settings' if user.must_change_password else 'dashboard'))
    labels = {'student': 'Student', 'advisor': 'Advisor', 'admin': 'Administrator'}
    return render_template('login.html', role=role, role_label=labels[role])


@app.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    flash('You have been signed out.', 'success')
    return redirect(url_for('home'))


NAVIGATION = {
    'student': [
        ('dashboard', 'Overview', 'layout-dashboard'), ('profile', 'My profile', 'user-round'),
        ('attendance', 'Attendance & leave', 'calendar-check'), ('tasks', 'Tasks & projects', 'kanban-square'),
        ('courses', 'Courses & syllabus', 'graduation-cap'), ('reviews', 'Reviews', 'clipboard-check'),
        ('feedback', 'Feedback', 'message-square-text'), ('messages', 'Messages', 'messages-square'), ('soft-skills', 'Soft skills', 'users-round'),
        ('leaderboard', 'Leaderboard', 'trophy'), ('fees', 'Fee records', 'wallet'),
        ('career', 'Career centre', 'briefcase-business'), ('notifications', 'Notifications', 'bell'),
        ('settings', 'Security settings', 'settings'),
    ],
    'advisor': [
        ('dashboard', 'Overview', 'layout-dashboard'), ('students', 'My students', 'users-round'),
        ('attendance', 'Attendance', 'calendar-check'), ('leave', 'Leave approvals', 'calendar-clock'),
        ('tasks', 'Tasks & projects', 'kanban-square'), ('courses', 'Courses & syllabus', 'graduation-cap'),
        ('reviews', 'Review reports', 'clipboard-check'), ('feedback', 'Feedback work', 'message-square-text'),
        ('soft-skills', 'Soft skills', 'presentation'), ('morning', 'Morning sessions', 'clock'),
        ('fees', 'Fee tracking', 'wallet'),
        ('messages', 'Student messages', 'messages-square'), ('notifications', 'Notifications', 'bell'),
        ('settings', 'Security settings', 'settings'),
    ],
    'admin': [
        ('dashboard', 'Overview', 'layout-dashboard'), ('advisors', 'Advisors', 'user-round-cog'),
        ('students', 'All students', 'users-round'), ('courses', 'Course catalogue', 'graduation-cap'),
        ('leave', 'Leave requests', 'calendar-clock'), ('fees', 'Fee records', 'wallet'),
        ('notifications', 'Notifications', 'bell'), ('settings', 'Security settings', 'settings'),
    ],
}

PAGE_NAMES = {item[0]: item[1] for menu in NAVIGATION.values() for item in menu}


def add_account(role, name, email, password, **fields):
    if not name.strip() or not email.strip() or not password:
        raise ValueError('Name, email and password are required.')
    email = email.strip().lower()
    if User.query.filter_by(email=email).first():
        raise ValueError('An account with that email already exists.')
    user = User(name=name.strip(), email=email, role=role, must_change_password=True, **fields)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    return user


def enrollment_for(student_id, course_id):
    return CourseEnrollment.query.filter_by(student_id=student_id, course_id=course_id).first()


def ordered_modules(course_id):
    return Module.query.filter_by(course_id=course_id).order_by(Module.position.asc()).all()


def module_is_unlocked(student_id, module):
    modules = ordered_modules(module.course_id)
    for previous in modules:
        if previous.id == module.id:
            return True
        if not ModuleCompletion.query.filter_by(student_id=student_id, module_id=previous.id).first():
            return False
    return False


def ensure_enrollment(student, course):
    """Ensure the assigned course is the student's active enrollment."""
    existing = enrollment_for(student.id, course.id)
    if not existing:
        existing = CourseEnrollment(
            student_id=student.id, course_id=course.id, sequence=course.id,
            status='In Progress', started_at=datetime.utcnow(),
        )
        db.session.add(existing)
    else:
        existing.status = 'In Progress'
        existing.started_at = existing.started_at or datetime.utcnow()
        existing.completed_at = None
    student.course_id = course.id
    return existing


def assign_learning_path(student, selected_course):
    """Assign the selected course plus later catalogue courses as locked steps."""
    active_courses = Course.query.filter_by(is_active=True).order_by(Course.id.asc()).all()
    course_ids = [course.id for course in active_courses]
    if selected_course.id not in course_ids:
        raise ValueError('Choose an active course from the catalogue.')

    selected_index = course_ids.index(selected_course.id)
    active_enrollment = ensure_enrollment(student, selected_course)
    active_enrollment.sequence = selected_index + 1

    for index, next_course in enumerate(active_courses[selected_index + 1:], start=selected_index + 2):
        enrollment = enrollment_for(student.id, next_course.id)
        if not enrollment:
            enrollment = CourseEnrollment(
                student_id=student.id,
                course_id=next_course.id,
                sequence=index,
                status='Locked',
            )
            db.session.add(enrollment)
        else:
            enrollment.sequence = index
            if enrollment.status != 'Completed':
                enrollment.status = 'Locked'
                enrollment.completed_at = None
    return active_enrollment


def process_action(role, page):
    action = request.form.get('action', '')

    if action == 'create_advisor' and role == 'admin':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '').strip() or secrets.token_urlsafe(9)
        advisor = add_account('advisor', name, email, password, created_by_id=current_user.id)
        notify(advisor.id, 'Welcome to Bridgeon', 'Your advisor account is ready. Change your temporary password after signing in.')
        db.session.commit()
        try:
            mailed = send_invite_email(email, name, password, 'advisor')
        except Exception:
            mailed = False
        flash(f'Advisor created: {email} · Temporary password: {password}' + (' · Email sent.' if mailed else ' · Share these credentials securely.'), 'success')
        return

    if action == 'toggle_user' and role == 'admin':
        user = db.session.get(User, int(request.form.get('user_id', 0)))
        if not user or user.role == 'admin':
            raise ValueError('That account cannot be changed.')
        user.is_active = not user.is_active
        notify(user.id, 'Account status updated', 'Your account has been enabled.' if user.is_active else 'Your account has been disabled.')
        db.session.commit()
        flash(f'{user.name} is now {"active" if user.is_active else "disabled"}.', 'success')
        return

    if action == 'assign_student' and role == 'admin':
        student = db.session.get(User, int(request.form.get('student_id', 0)))
        advisor_id = request.form.get('advisor_id', '').strip()
        course_id = request.form.get('course_id', '').strip()
        advisor = db.session.get(User, int(advisor_id)) if advisor_id.isdigit() else None
        course = db.session.get(Course, int(course_id)) if course_id.isdigit() else None
        if not student or student.role != 'student':
            raise ValueError('Student account not found.')
        if advisor_id and (not advisor or advisor.role != 'advisor'):
            raise ValueError('Choose a valid advisor account.')
        if course_id and not course:
            raise ValueError('Choose a valid course.')
        previous_advisor_id = student.advisor_id
        previous_course_id = student.course_id
        student.advisor_id = advisor.id if advisor else None
        if previous_course_id and (not course or course.id != previous_course_id):
            previous_enrollment = enrollment_for(student.id, previous_course_id)
            if previous_enrollment and previous_enrollment.status == 'In Progress':
                previous_enrollment.status = 'Locked'
        student.course_id = course.id if course else None
        if course:
            assign_learning_path(student, course)
        if previous_advisor_id != student.advisor_id and student.advisor_id:
            # Move the student's active management records to the new advisor.
            LeaveRequest.query.filter_by(student_id=student.id).update({'advisor_id': student.advisor_id}, synchronize_session=False)
            Task.query.filter_by(student_id=student.id).update({'advisor_id': student.advisor_id}, synchronize_session=False)
            FeedbackAssignment.query.filter_by(student_id=student.id).update({'advisor_id': student.advisor_id}, synchronize_session=False)
            FeeRecord.query.filter_by(student_id=student.id).update({'advisor_id': student.advisor_id}, synchronize_session=False)
        if student.advisor_id:
            notify(student.advisor_id, 'Student assigned to you', f'{student.name} is now assigned to your advisor roster.')
        notify(student.id, 'Learning plan updated', f'Your advisor or course assignment has been updated. Course: {course.name if course else "Not assigned"}.')
        db.session.commit()
        flash('Student assignment updated.', 'success')
        return

    if action == 'create_student' and role == 'advisor':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        course_id = request.form.get('course_id', '').strip()
        password = request.form.get('password', '').strip() or secrets.token_urlsafe(9)
        course = db.session.get(Course, int(course_id)) if course_id.isdigit() else None
        if not course:
            raise ValueError('Choose a valid course for this student.')
        student = add_account(
            'student', name, email, password,
            created_by_id=current_user.id, advisor_id=current_user.id,
            course_id=course.id, batch=request.form.get('batch', '').strip(),
            phone=request.form.get('phone', '').strip(), branch=request.form.get('branch', '').strip(),
            qualification=request.form.get('qualification', '').strip(),
            guardian_name=request.form.get('guardian_name', '').strip(),
            guardian_phone=request.form.get('guardian_phone', '').strip(),
            address=request.form.get('address', '').strip(),
        )
        assign_learning_path(student, course)
        notify(student.id, 'Welcome to Bridgeon', f'Your advisor {current_user.name} created your student portal account and assigned {course.name}.')
        db.session.commit()
        try:
            mailed = send_invite_email(email, name, password, 'student')
        except Exception:
            mailed = False
        flash(f'Student created: {email} · Temporary password: {password}' + (' · Email sent.' if mailed else ' · Share these credentials securely.'), 'success')
        return

    if action == 'create_course' and role in {'admin', 'advisor'}:
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        if not name:
            raise ValueError('Course name is required.')
        if Course.query.filter_by(name=name).first():
            raise ValueError('A course with this name already exists.')
        course = Course(name=name, description=description, duration=request.form.get('duration', '').strip(), course_type=request.form.get('course_type', 'Offline'))
        db.session.add(course)
        db.session.commit()
        flash('Course added to the catalogue.', 'success')
        return

    if action == 'create_module' and role in {'admin', 'advisor'}:
        course = db.session.get(Course, int(request.form.get('course_id', 0)))
        title = request.form.get('title', '').strip()
        if not course or not title:
            raise ValueError('Choose a course and enter a module title.')
        module = Module(course_id=course.id, title=title, description=request.form.get('description', '').strip(), position=Module.query.filter_by(course_id=course.id).count() + 1)
        db.session.add(module)
        db.session.commit()
        flash(f'Module added to {course.name}.', 'success')
        return

    if action == 'create_lesson' and role in {'admin', 'advisor'}:
        module = db.session.get(Module, int(request.form.get('module_id', 0)))
        title = request.form.get('title', '').strip()
        if not module or not title:
            raise ValueError('Choose a module and enter a lesson title.')
        lesson = Lesson(module_id=module.id, title=title, description=request.form.get('description', '').strip(), resource_url=request.form.get('resource_url', '').strip(), position=Lesson.query.filter_by(module_id=module.id).count() + 1)
        db.session.add(lesson)
        db.session.commit()
        flash('Lesson added to the syllabus.', 'success')
        return

    if action == 'mark_lesson_complete' and role == 'student':
        lesson = db.session.get(Lesson, int(request.form.get('lesson_id', 0)))
        module = db.session.get(Module, lesson.module_id) if lesson else None
        enrollment = enrollment_for(current_user.id, current_user.course_id) if current_user.course_id else None
        if not lesson or not module or module.course_id != current_user.course_id or not enrollment or enrollment.status != 'In Progress':
            raise ValueError('This lesson is not part of your active course.')
        if not module_is_unlocked(current_user.id, module):
            raise ValueError('Finish the previous week before opening this week.')
        if ModuleCompletion.query.filter_by(student_id=current_user.id, module_id=module.id).first():
            raise ValueError('This week is already completed and locked.')
        progress = LessonProgress.query.filter_by(student_id=current_user.id, lesson_id=lesson.id).first()
        if not progress:
            progress = LessonProgress(student_id=current_user.id, lesson_id=lesson.id, is_complete=True)
            db.session.add(progress)
        else:
            progress.is_complete = not progress.is_complete
            progress.completed_at = datetime.utcnow()
        db.session.commit()
        flash('Topic progress updated.', 'success')
        return

    if action == 'finish_week' and role == 'student':
        module = db.session.get(Module, int(request.form.get('module_id', 0)))
        enrollment = enrollment_for(current_user.id, current_user.course_id) if current_user.course_id else None
        if not module or module.course_id != current_user.course_id or not enrollment or enrollment.status != 'In Progress':
            raise ValueError('This week is not part of your active course.')
        if not module_is_unlocked(current_user.id, module):
            raise ValueError('Finish the previous week first.')
        lessons = Lesson.query.filter_by(module_id=module.id).all()
        done_ids = {row.lesson_id for row in LessonProgress.query.filter_by(student_id=current_user.id, is_complete=True).all()}
        if not lessons or any(lesson.id not in done_ids for lesson in lessons):
            raise ValueError('Complete every daily topic before finishing this week.')
        if not ModuleCompletion.query.filter_by(student_id=current_user.id, module_id=module.id).first():
            db.session.add(ModuleCompletion(student_id=current_user.id, module_id=module.id))
        db.session.commit()
        flash(f'{module.title} completed. The next week is now unlocked.', 'success')
        return

    if action == 'finish_course' and role == 'student':
        enrollment = enrollment_for(current_user.id, current_user.course_id) if current_user.course_id else None
        if not enrollment or enrollment.status != 'In Progress':
            raise ValueError('There is no active course to finish.')
        modules = ordered_modules(enrollment.course_id)
        completed_ids = {row.module_id for row in ModuleCompletion.query.filter_by(student_id=current_user.id).all()}
        if not modules or any(module.id not in completed_ids for module in modules):
            raise ValueError('Finish all 10 weeks before completing this course.')
        enrollment.status = 'Completed'
        enrollment.completed_at = datetime.utcnow()
        next_enrollment = CourseEnrollment.query.filter(
            CourseEnrollment.student_id == current_user.id,
            CourseEnrollment.sequence > enrollment.sequence,
            CourseEnrollment.status == 'Locked',
        ).order_by(CourseEnrollment.sequence.asc()).first()
        if next_enrollment:
            next_enrollment.status = 'In Progress'
            next_enrollment.started_at = datetime.utcnow()
            current_user.course_id = next_enrollment.course_id
            next_course = db.session.get(Course, next_enrollment.course_id)
            notify(current_user.id, 'New course unlocked', f'{next_course.name} is now available. Start your next learning journey.')
        else:
            current_user.course_id = None
            notify(current_user.id, 'Course completed', 'You completed every course currently assigned to your learning path.')
        db.session.commit()
        if next_enrollment:
            flash('Course completed. Your next course has been unlocked.', 'success')
        else:
            flash('Course completed. Your advisor can assign another course to your learning path.', 'success')
        return

    if action == 'request_leave' and role == 'student':
        if not current_user.advisor_id:
            raise ValueError('Your account has no advisor assigned. Contact the administrator.')
        raw_days = request.form.get('selected_dates', '').strip()
        selected = []
        for value in raw_days.split(','):
            value = value.strip()
            if value:
                selected.append(parse_date(value, 'leave date'))
        selected = sorted(set(selected))
        if not selected:
            raise ValueError('Select at least one current or future date on the calendar.')
        today = india_today()
        if any(day < today for day in selected):
            raise ValueError(f'Past dates cannot be requested. Today is {today:%d %b %Y}.')
        description = request.form.get('description', '').strip()
        if not description:
            raise ValueError('Add a short explanation for your leave request.')
        active_leaves = LeaveRequest.query.filter(
            LeaveRequest.student_id == current_user.id,
            LeaveRequest.status.in_(['Pending', 'Approved']),
        ).all()
        already_booked = set()
        for existing in active_leaves:
            already_booked.update(selected_leave_dates(existing))
        overlap = sorted(set(selected) & already_booked)
        if overlap:
            raise ValueError('These dates already have a pending or approved leave request: ' + ', '.join(day.strftime('%d %b') for day in overlap))
        attachment = save_upload(request.files.get('attachment'), 'leave')
        leave = LeaveRequest(
            student_id=current_user.id, advisor_id=current_user.advisor_id,
            start_date=selected[0], end_date=selected[-1],
            selected_dates=','.join(day.isoformat() for day in selected),
            leave_type=request.form.get('leave_type', 'Casual'),
            description=description, attachment=attachment,
        )
        db.session.add(leave)
        notify(current_user.advisor_id, 'New leave request', f'{current_user.name} requested {len(selected)} day(s): {format_leave_dates(leave)}.')
        notify(current_user.id, 'Leave request submitted', 'Your request is pending advisor review.')
        db.session.commit()
        flash('Leave request sent to your advisor.', 'success')
        return

    if action == 'cancel_leave' and role == 'student':
        leave = db.session.get(LeaveRequest, int(request.form.get('leave_id', 0)))
        if not leave or leave.student_id != current_user.id or leave.status != 'Pending':
            raise ValueError('Only your pending leave requests can be cancelled.')
        db.session.delete(leave)
        db.session.commit()
        flash('Pending leave request cancelled.', 'success')
        return

    if action == 'leave_decision' and role in {'advisor', 'admin'}:
        leave = db.session.get(LeaveRequest, int(request.form.get('leave_id', 0)))
        if not leave or (role == 'advisor' and not student_in_scope(leave.student_id)):
            raise ValueError('You cannot review this leave request.')
        decision = request.form.get('decision', '')
        if decision not in {'Approved', 'Rejected'}:
            raise ValueError('Choose approve or reject.')
        if leave.status != 'Pending':
            raise ValueError('This request has already been reviewed.')
        leave.advisor_id = current_user.id if role == 'advisor' else leave.advisor_id
        leave.status = decision
        leave.advisor_note = request.form.get('advisor_note', '').strip()
        leave.reviewed_at = datetime.utcnow()
        notify(leave.student_id, f'Leave request {decision.lower()}', leave.advisor_note or f'Your leave request was {decision.lower()}.')
        db.session.commit()
        flash(f'Leave request {decision.lower()}.', 'success')
        return

    if action == 'save_attendance' and role == 'advisor':
        student = student_in_scope(request.form.get('student_id'))
        if not student:
            raise ValueError('Choose one of your assigned students.')
        attendance_date = parse_date(request.form.get('attendance_date'))
        status = request.form.get('status', 'Present')
        if status not in {'Present', 'Late', 'Half Day', 'Excused', 'Unexcused', 'Absent'}:
            raise ValueError('Invalid attendance status.')
        record = Attendance.query.filter_by(student_id=student.id, attendance_date=attendance_date).first()
        if not record:
            record = Attendance(student_id=student.id, advisor_id=current_user.id, attendance_date=attendance_date)
            db.session.add(record)
        record.status = status
        record.check_in = request.form.get('check_in', '').strip()
        record.check_out = request.form.get('check_out', '').strip()
        record.remarks = request.form.get('remarks', '').strip()
        notify(student.id, 'Attendance updated', f'Your attendance for {attendance_date:%d %b %Y} was recorded as {status}.')
        db.session.commit()
        flash('Attendance record saved.', 'success')
        return

    if action == 'create_task' and role == 'advisor':
        student = student_in_scope(request.form.get('student_id'))
        title = request.form.get('title', '').strip()
        if not student or not title:
            raise ValueError('Choose a student and enter a task title.')
        due = request.form.get('due_date', '').strip()
        task = Task(student_id=student.id, advisor_id=current_user.id, title=title, description=request.form.get('description', '').strip(), due_date=parse_date(due, 'due date') if due else None)
        db.session.add(task)
        notify(student.id, 'New task assigned', f'Your advisor assigned: {title}.')
        db.session.commit()
        flash('Task assigned to the student.', 'success')
        return

    if action == 'submit_task' and role == 'student':
        task = db.session.get(Task, int(request.form.get('task_id', 0)))
        if not task or task.student_id != current_user.id or task.status == 'Completed':
            raise ValueError('This task cannot be submitted.')
        repo = request.form.get('repository_url', '').strip()
        if not repo:
            raise ValueError('Add your repository or project link.')
        task.repository_url = repo
        task.submission_note = request.form.get('submission_note', '').strip()
        task.status = 'Submitted'
        task.submitted_at = datetime.utcnow()
        notify(task.advisor_id, 'Task submitted', f'{current_user.name} submitted {task.title}.')
        db.session.commit()
        flash('Your task has been submitted for review.', 'success')
        return

    if action == 'task_review' and role == 'advisor':
        task = db.session.get(Task, int(request.form.get('task_id', 0)))
        if not task or not student_in_scope(task.student_id):
            raise ValueError('You cannot review this task.')
        status = request.form.get('status', '')
        if status not in {'In Progress', 'Re-Review', 'Completed'}:
            raise ValueError('Choose a valid task status.')
        task.advisor_id = current_user.id
        task.status = status
        task.advisor_feedback = request.form.get('advisor_feedback', '').strip()
        notify(task.student_id, 'Task status updated', f'{task.title} is now {status}. {task.advisor_feedback}')
        db.session.commit()
        flash('Task review saved.', 'success')
        return

    if action == 'create_review' and role == 'advisor':
        student = student_in_scope(request.form.get('student_id'))
        title = request.form.get('title', '').strip()
        if not student or not title:
            raise ValueError('Choose a student and enter a review title.')
        scores = []
        for field in ['technical_score', 'task_score', 'attendance_score', 'discipline_score']:
            try:
                score = float(request.form.get(field, '0'))
            except ValueError:
                raise ValueError('Scores must be numbers between 0 and 10.')
            if score < 0 or score > 10:
                raise ValueError('Each score must be between 0 and 10.')
            scores.append(score)
        reviewer_name = request.form.get('reviewer_name', '').strip()
        reviewer = next((item for item in REVIEWERS if item[0] == reviewer_name), None)
        if not reviewer:
            raise ValueError('Choose a valid subject reviewer. The advisor is not automatically the reviewer.')
        review = Review(student_id=student.id, advisor_id=current_user.id, title=title, week=request.form.get('week', '').strip(), review_date=parse_date(request.form.get('review_date'), 'review date') if request.form.get('review_date') else india_today(), technical_score=scores[0], task_score=scores[1], attendance_score=scores[2], discipline_score=scores[3], remarks=request.form.get('remarks', '').strip(), reviewer_feedback=request.form.get('reviewer_feedback', '').strip(), reviewer_name=reviewer[0], reviewer_role=reviewer[1])
        db.session.add(review)
        week_txt = request.form.get('week', '').strip()
        sched = ScheduledReview.query.filter_by(student_id=student.id, status='Scheduled').filter(
            db.or_(ScheduledReview.week == week_txt, ScheduledReview.title == title)
        ).first() or ScheduledReview.query.filter_by(student_id=student.id, status='Scheduled').order_by(ScheduledReview.scheduled_date.asc()).first()
        if sched:
            sched.status = 'Completed'
        notify(student.id, 'Review report published', f'Your advisor published the review: {title}.')
        db.session.commit()
        flash('Review report published to the student portal.', 'success')
        return

    if action == 'schedule_review' and role == 'advisor':
        student = student_in_scope(request.form.get('student_id'))
        title = request.form.get('title', '').strip()
        sched_date = parse_date(request.form.get('scheduled_date'), 'scheduled review date')
        if not student or not title:
            raise ValueError('Choose a student, review title, and scheduled date.')
        reviewer_name = request.form.get('reviewer_name', '').strip()
        reviewer = next((item for item in REVIEWERS if item[0] == reviewer_name), None)
        rev_name = reviewer[0] if reviewer else (reviewer_name or 'Subject Reviewer')
        rev_role = reviewer[1] if reviewer else 'Subject Reviewer'
        week_txt = request.form.get('week', '').strip() or 'Next Week'
        notes_txt = request.form.get('notes', '').strip()
        sr = ScheduledReview(
            student_id=student.id, advisor_id=current_user.id,
            title=title, week=week_txt, scheduled_date=sched_date,
            reviewer_name=rev_name, reviewer_role=rev_role, notes=notes_txt, status='Scheduled',
        )
        db.session.add(sr)
        notify(student.id, 'Upcoming review assigned', f'{title} ({week_txt}) scheduled for {sched_date.strftime("%d %b %Y")}.')
        db.session.commit()
        flash(f'Review "{title}" assigned to {student.name} for {sched_date.strftime("%d %b %Y")}.', 'success')
        return

    if action == 'update_scheduled_review' and role == 'advisor':
        sr = db.session.get(ScheduledReview, int(request.form.get('scheduled_id', 0)))
        new_status = request.form.get('status', '').strip()
        if not sr or not student_in_scope(sr.student_id) or new_status not in {'Scheduled', 'Completed', 'Cancelled'}:
            raise ValueError('Invalid scheduled review update.')
        sr.status = new_status
        db.session.commit()
        flash(f'Scheduled review marked as {new_status}.', 'success')
        return

    if action == 'assign_morning_session' and role == 'advisor':
        raw_ids = [sid for sid in request.form.getlist('student_ids') if str(sid).isdigit()]
        single_id = request.form.get('student_id', '').strip()
        if single_id.isdigit() and single_id not in raw_ids:
            raw_ids.append(single_id)
        selected_students = [s for s in (student_in_scope(sid) for sid in raw_ids) if s is not None]
        if not selected_students:
            raise ValueError('Select at least one assigned student for the morning session.')
        session_date = parse_date(request.form.get('session_date') or (india_today() + timedelta(days=1)).isoformat(), 'morning session date')
        session_type = request.form.get('session_type', 'Topic Presentation').strip() or 'Topic Presentation'
        topic = request.form.get('topic', '').strip()
        if not topic:
            raise ValueError('Enter what the student(s) should present or speak about.')
        notes = request.form.get('notes', '').strip()
        send_wa = request.form.get('send_whatsapp', '1') in {'1', 'true', 'on', 'yes'}

        sent_ok, no_phone, wa_fail = [], [], []
        for student in selected_students:
            raw_phone = (student.phone or '').strip()
            norm_phone = normalize_whatsapp_phone(raw_phone)
            ms = MorningSession(
                student_id=student.id,
                advisor_id=current_user.id,
                session_date=session_date,
                session_type=session_type,
                topic=topic,
                notes=notes,
                status='Assigned',
                wa_phone=raw_phone,
                wa_status='Pending' if send_wa else 'Skipped',
            )
            db.session.add(ms)
            notify(
                student.id,
                'Morning session assigned',
                f'{session_date:%d %b %Y}: {session_type} — {topic}.',
            )
            if send_wa:
                if not norm_phone:
                    ms.wa_status = 'No Phone'
                    ms.wa_detail = 'No valid WhatsApp number saved in student profile.'
                    no_phone.append(student.name)
                else:
                    msg_text = build_morning_whatsapp_message(student, current_user, ms)
                    ok, detail = send_whatsapp_via_bot(norm_phone, msg_text, student.name)
                    if ok:
                        ms.wa_status = 'Sent'
                        ms.wa_detail = detail[:250]
                        ms.wa_sent_at = datetime.utcnow()
                        sent_ok.append(f'{student.name} (+{norm_phone})')
                    else:
                        ms.wa_status = 'Failed'
                        ms.wa_detail = detail[:250]
                        wa_fail.append(f'{student.name}: {detail}')
        db.session.commit()
        parts = [f'Morning session assigned for {len(selected_students)} student(s) on {session_date:%d %b %Y}.']
        if sent_ok:
            parts.append('WhatsApp sent to ' + ', '.join(sent_ok) + '.')
        if no_phone:
            parts.append('Missing profile phone for: ' + ', '.join(no_phone) + '.')
        if wa_fail:
            parts.append('WhatsApp pending/error: ' + '; '.join(wa_fail) + '.')
        flash(' '.join(parts), 'warning' if (wa_fail or no_phone) and not sent_ok else 'success')
        return

    if action == 'resend_morning_wa' and role == 'advisor':
        ms = db.session.get(MorningSession, int(request.form.get('morning_id', 0)))
        if not ms or not student_in_scope(ms.student_id):
            raise ValueError('Morning session record not found.')
        student = db.session.get(User, ms.student_id)
        raw_phone = (student.phone or '').strip() if student else ''
        norm_phone = normalize_whatsapp_phone(raw_phone)
        ms.wa_phone = raw_phone
        if not norm_phone:
            ms.wa_status = 'No Phone'
            ms.wa_detail = 'No valid phone number in student profile.'
            db.session.commit()
            raise ValueError(f'{student.name if student else "Student"} has no phone number saved in their profile.')
        ok, detail = send_whatsapp_via_bot(norm_phone, build_morning_whatsapp_message(student, current_user, ms), student.name)
        if ok:
            ms.wa_status = 'Sent'
            ms.wa_detail = detail[:250]
            ms.wa_sent_at = datetime.utcnow()
            db.session.commit()
            flash(f'WhatsApp reminder sent to {student.name} (+{norm_phone}).', 'success')
        else:
            ms.wa_status = 'Failed'
            ms.wa_detail = detail[:250]
            db.session.commit()
            raise ValueError(f'WhatsApp send failed: {detail}')
        return

    if action == 'update_morning_session' and role == 'advisor':
        ms = db.session.get(MorningSession, int(request.form.get('morning_id', 0)))
        new_status = request.form.get('status', '').strip()
        if not ms or not student_in_scope(ms.student_id) or new_status not in {'Assigned', 'Completed', 'Cancelled'}:
            raise ValueError('Invalid morning session update.')
        ms.status = new_status
        db.session.commit()
        flash(f'Morning session marked as {new_status}.', 'success')
        return

    if action == 'create_feedback' and role == 'advisor':
        student = student_in_scope(request.form.get('student_id'))
        title = request.form.get('title', '').strip()
        if not student or not title:
            raise ValueError('Choose a student and enter an assignment title.')
        due = request.form.get('due_date', '').strip()
        assignment = FeedbackAssignment(student_id=student.id, advisor_id=current_user.id, title=title, description=request.form.get('description', '').strip(), due_date=parse_date(due, 'due date') if due else None)
        db.session.add(assignment)
        notify(student.id, 'New feedback assignment', f'Your advisor assigned: {title}.')
        db.session.commit()
        flash('Feedback assignment created.', 'success')
        return

    if action == 'submit_feedback' and role == 'student':
        assignment = db.session.get(FeedbackAssignment, int(request.form.get('assignment_id', 0)))
        response = request.form.get('response', '').strip()
        if not assignment or assignment.student_id != current_user.id or not response:
            raise ValueError('Enter your response for a valid assignment.')
        assignment.response = response
        assignment.status = 'Completed'
        assignment.submitted_at = datetime.utcnow()
        notify(assignment.advisor_id, 'Feedback submitted', f'{current_user.name} submitted {assignment.title}.')
        db.session.commit()
        flash('Your response has been submitted.', 'success')
        return

    if action == 'create_session' and role == 'advisor':
        title = request.form.get('title', '').strip()
        if not title:
            raise ValueError('Session title is required.')
        try:
            starts_at = datetime.fromisoformat(request.form.get('starts_at', ''))
        except ValueError:
            raise ValueError('Choose a valid session date and time.')
        session = SoftSkillSession(advisor_id=current_user.id, title=title, category=request.form.get('category', 'Soft skill'), starts_at=starts_at, location=request.form.get('location', '').strip(), trainer=request.form.get('trainer', '').strip())
        db.session.add(session)
        db.session.flush()
        for student in assigned_students(current_user.id):
            db.session.add(SoftSkillAttendance(session_id=session.id, student_id=student.id, status='Absent'))
            notify(student.id, 'New soft-skill session', f'{title} is scheduled for {starts_at:%d %b %Y, %I:%M %p}.')
        db.session.commit()
        flash('Session scheduled for your assigned students.', 'success')
        return

    if action == 'mark_soft_attendance' and role == 'advisor':
        session = db.session.get(SoftSkillSession, int(request.form.get('session_id', 0)))
        student = student_in_scope(request.form.get('student_id'))
        if not session or session.advisor_id != current_user.id or not student:
            raise ValueError('Choose a valid session and assigned student.')
        status = request.form.get('status', 'Absent')
        if status not in {'Present', 'Absent', 'Late', 'Excused'}:
            raise ValueError('Invalid session attendance status.')
        row = SoftSkillAttendance.query.filter_by(session_id=session.id, student_id=student.id).first()
        if not row:
            row = SoftSkillAttendance(session_id=session.id, student_id=student.id)
            db.session.add(row)
        row.status = status
        row.remarks = request.form.get('remarks', '').strip()
        notify(student.id, 'Soft-skill attendance updated', f'{session.title}: {status}.')
        db.session.commit()
        flash('Soft-skill attendance updated.', 'success')
        return

    if action == 'create_fee' and role in {'advisor', 'admin'}:
        student = student_in_scope(request.form.get('student_id'))
        label = request.form.get('label', '').strip()
        try:
            amount = Decimal(request.form.get('amount', '0'))
            fine = Decimal(request.form.get('fine', '0') or '0')
        except Exception:
            raise ValueError('Enter valid fee amounts.')
        if not student or not label or amount <= 0 or fine < 0:
            raise ValueError('Choose a student, fee name and valid amount.')
        due = request.form.get('due_date', '').strip()
        fee = FeeRecord(student_id=student.id, advisor_id=current_user.id, label=label, amount=amount, fine=fine, due_date=parse_date(due, 'due date') if due else None)
        db.session.add(fee)
        notify(student.id, 'New fee record', f'{label}: ₹{amount}.')
        db.session.commit()
        flash('Fee record added.', 'success')
        return

    if action == 'mark_fee_paid' and role == 'admin':
        fee = db.session.get(FeeRecord, int(request.form.get('fee_id', 0)))
        if not fee:
            raise ValueError('Fee record not found.')
        fee.status = 'Paid'
        fee.paid_at = datetime.utcnow()
        fee.receipt_number = fee.receipt_number or f'BR-{datetime.utcnow():%y%m%d}-{fee.id:05d}'
        notify(fee.student_id, 'Fee payment recorded', f'{fee.label} is marked as paid. Receipt: {fee.receipt_number}.')
        db.session.commit()
        flash('Payment status updated.', 'success')
        return

    if action == 'update_profile' and role == 'student':
        current_user.name = request.form.get('name', '').strip() or current_user.name
        current_user.phone = request.form.get('phone', '').strip()
        current_user.branch = request.form.get('branch', '').strip()
        current_user.address = request.form.get('address', '').strip()
        current_user.qualification = request.form.get('qualification', current_user.qualification).strip()
        current_user.guardian_name = request.form.get('guardian_name', current_user.guardian_name).strip()
        current_user.guardian_phone = request.form.get('guardian_phone', current_user.guardian_phone).strip()
        if 'github' in request.form:
            current_user.github = request.form.get('github', '').strip()
        if 'linkedin' in request.form:
            current_user.linkedin = request.form.get('linkedin', '').strip()
        if 'leetcode' in request.form:
            current_user.leetcode = request.form.get('leetcode', '').strip()
        db.session.commit()
        flash('Profile updated.', 'success')
        return

    if action == 'upload_resume' and role == 'student':
        filename = save_upload(request.files.get('resume'), 'resume')
        if not filename:
            raise ValueError('Choose a resume file to upload.')
        if current_user.resume_filename:
            old = UPLOAD_DIR / current_user.resume_filename
            if old.exists():
                old.unlink()
        current_user.resume_filename = filename
        db.session.commit()
        flash('Resume uploaded successfully.', 'success')
        return

    if action == 'change_password':
        old_password = request.form.get('current_password', '')
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        if not current_user.check_password(old_password):
            raise ValueError('Your current password is incorrect.')
        if len(new_password) < 10:
            raise ValueError('Use at least 10 characters for the new password.')
        if new_password != confirm_password:
            raise ValueError('The new passwords do not match.')
        current_user.set_password(new_password)
        current_user.must_change_password = False
        db.session.commit()
        flash('Password updated. Your account is now protected with the new password.', 'success')
        return

    if action == 'send_comment' and role in {'advisor', 'student'}:
        message = request.form.get('message', '').strip()
        if role == 'advisor':
            student = student_in_scope(request.form.get('student_id'))
            advisor = current_user
            recipient_id = student.id if student else None
        else:
            student = current_user
            advisor = db.session.get(User, current_user.advisor_id) if current_user.advisor_id else None
            recipient_id = advisor.id if advisor else None
        if not student or not advisor or not message:
            raise ValueError('A valid advisor/student conversation and message are required.')
        db.session.add(Comment(student_id=student.id, advisor_id=advisor.id, sender_id=current_user.id, message=message))
        notify(recipient_id, 'New portal message', f'{current_user.name}: {message[:150]}')
        db.session.commit()
        flash('Message sent.', 'success')
        return

    if action == 'mark_notifications_read':
        Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
        db.session.commit()
        flash('Notifications marked as read.', 'success')
        return

    raise ValueError('That action is not available for this account.')


@app.route('/api/student/live_context', methods=['GET'])
@login_required
def student_live_context():
    target = current_user
    if current_user.role in {'advisor', 'admin'} and request.args.get('student_id'):
        cand = db.session.get(User, int(request.args.get('student_id')))
        if cand and cand.role == 'student' and (current_user.role == 'admin' or cand.advisor_id == current_user.id):
            target = cand
    if target.role != 'student':
        return jsonify({'error': 'Student account required.'}), 400
    tracking = student_live_tracking_data(target)
    nxt = ScheduledReview.query.filter_by(student_id=target.id, status='Scheduled').order_by(ScheduledReview.scheduled_date.asc()).first()
    nxt_m = MorningSession.query.filter(MorningSession.student_id == target.id, MorningSession.status == 'Assigned', MorningSession.session_date >= india_today()).order_by(MorningSession.session_date.asc()).first()
    now_ist_naive = datetime.now(ZoneInfo('Asia/Kolkata')).replace(tzinfo=None)
    att_rows = SoftSkillAttendance.query.filter_by(student_id=target.id).all()
    sids = [r.session_id for r in att_rows]
    upcoming_ss = SoftSkillSession.query.filter(
        SoftSkillSession.id.in_(sids),
        SoftSkillSession.starts_at >= now_ist_naive,
    ).order_by(SoftSkillSession.starts_at.asc()).all() if sids else []
    if not upcoming_ss and target.advisor_id:
        upcoming_ss = SoftSkillSession.query.filter(
            SoftSkillSession.advisor_id == target.advisor_id,
            SoftSkillSession.starts_at >= now_ist_naive,
        ).order_by(SoftSkillSession.starts_at.asc()).all()
    pending_fees = FeeRecord.query.filter_by(student_id=target.id, status='Pending').all()
    return jsonify({
        'student_name': target.name,
        'batch': target.batch or '',
        'course': target.course.name if target.course else '',
        'advisor': target.advisor.name if target.advisor else '',
        'live_tracking': tracking,
        'next_review': {
            'id': nxt.id, 'title': nxt.title, 'week': nxt.week,
            'scheduled_date': nxt.scheduled_date.strftime('%d %b %Y'),
            'scheduled_iso': nxt.scheduled_date.isoformat(),
            'reviewer_name': nxt.reviewer_name, 'reviewer_role': nxt.reviewer_role,
            'notes': nxt.notes,
        } if nxt else None,
        'next_morning': {
            'id': nxt_m.id, 'session_date': nxt_m.session_date.strftime('%d %b %Y'),
            'session_iso': nxt_m.session_date.isoformat(), 'session_type': nxt_m.session_type,
            'topic': nxt_m.topic, 'notes': nxt_m.notes,
        } if nxt_m else None,
        'upcoming_softskills': [
            {
                'id': s.id, 'title': s.title, 'category': s.category,
                'starts_at': s.starts_at.strftime('%d %b %Y · %I:%M %p'),
                'trainer': s.trainer, 'location': s.location,
            }
            for s in upcoming_ss
        ],
        'pending_fees_total': float(sum((f.amount or 0) + (f.fine or 0) for f in pending_fees)),
        'pending_fees_count': len(pending_fees),
    })


@app.route('/api/fees_lookup', methods=['GET'])
@login_required
def fees_lookup():
    if current_user.role not in {'advisor', 'admin'}:
        return jsonify({'error': 'Advisor or Admin access required.'}), 403
    sq = request.args.get('student_name', '').strip().lower()
    if current_user.role == 'advisor':
        students = assigned_students(current_user.id)
    else:
        students = User.query.filter_by(role='student').order_by(User.name.asc()).all()
    matched = [s for s in students if not sq or sq in s.name.lower() or sq in s.email.lower()]
    if sq and not matched:
        return jsonify({'totalDue': 0, 'totalPaid': 0, 'items': [], 'student_filter': sq, 'error': f'No student found matching {sq}.'})
    target_ids = [s.id for s in (matched[:1] if sq else matched)]
    s_names = {s.id: s.name for s in students}
    rows = FeeRecord.query.filter(FeeRecord.student_id.in_(target_ids)).order_by(FeeRecord.created_at.desc()).all() if target_ids else []
    due = float(sum((r.amount or 0) + (r.fine or 0) for r in rows if r.status == 'Pending'))
    paid = float(sum((r.amount or 0) for r in rows if r.status == 'Paid'))
    return jsonify({
        'student_filter': s_names.get(matched[0].id, sq) if (sq and matched) else '',
        'totalDue': due,
        'totalPaid': paid,
        'items': [
            {
                'id': r.id, 'student': s_names.get(r.student_id, ''), 'title': r.label,
                'amount': float(r.amount or 0), 'fine': float(r.fine or 0),
                'dueDate': r.due_date.strftime('%d %b %Y') if r.due_date else '—',
                'status': r.status, 'receipt': r.receipt_number or '', 'isPaid': r.status == 'Paid',
            }
            for r in rows[:50]
        ],
    })


@app.route('/api/advisor/scheduled_reviews', methods=['GET'])
@login_required
def advisor_scheduled_reviews_api():
    if current_user.role != 'advisor':
        return jsonify({'error': 'Advisor access required.'}), 403
    students = {s.id: s.name for s in assigned_students(current_user.id)}
    rows = ScheduledReview.query.filter_by(advisor_id=current_user.id).order_by(ScheduledReview.scheduled_date.asc()).all()
    return jsonify({
        'items': [
            {
                'id': r.id, 'student_id': r.student_id, 'student_name': students.get(r.student_id, 'Student'),
                'title': r.title, 'week': r.week, 'scheduled_date': r.scheduled_date.strftime('%d %b %Y'),
                'scheduled_iso': r.scheduled_date.isoformat(), 'reviewer_name': r.reviewer_name,
                'notes': r.notes, 'status': r.status,
            }
            for r in rows
        ]
    })


def normalize_whatsapp_phone(raw_phone):
    digits = ''.join(ch for ch in str(raw_phone or '') if ch.isdigit())
    if not digits:
        return ''
    if digits.startswith('00'):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith('0'):
        digits = '91' + digits[1:]
    elif len(digits) == 10:
        digits = '91' + digits
    return digits if 8 <= len(digits) <= 15 else ''


def build_morning_whatsapp_message(student, advisor, session_obj):
    notes_line = f"\n📌 *Preparation Notes:* {session_obj.notes}" if (session_obj.notes or '').strip() else ""
    adv_name = advisor.name if advisor else "Your Advisor"
    return (
        "🌅 *Bridgeon Morning Session Reminder*\n\n"
        f"Hi *{student.name}*,\n"
        "You have been assigned to lead the morning session activity. Please come prepared!\n\n"
        f"📅 *Date:* {session_obj.session_date.strftime('%A, %d %B %Y')}\n"
        "⏰ *Session Time:* 09:00 AM IST (Morning Stand-Up)\n"
        f"🎙️ *Activity Type:* {session_obj.session_type}\n"
        f"📝 *Topic / Brief:* {session_obj.topic}"
        f"{notes_line}\n"
        f"👨‍🏫 *Assigned By:* {adv_name} (Advisor)\n\n"
        "All the best! Please be ready on stage/online on time.\n"
        "— _Bridgeon LMS_"
    )


def wa_bot_status():
    import json as _json
    import urllib.request as _urlreq
    wa_url = os.getenv('WA_BOT_URL', '').strip().rstrip('/')
    wa_sec = os.getenv('WA_BOT_SECRET', '').strip()
    if not wa_url:
        return {'ok': False, 'connected': False, 'state': 'not_configured', 'last_error': 'Set WA_BOT_URL to enable external WhatsApp delivery.'}
    try:
        req = _urlreq.Request(f'{wa_url}/status', headers={'X-WA-Secret': wa_sec})
        with _urlreq.urlopen(req, timeout=4) as resp:
            return _json.loads(resp.read().decode('utf-8'))
    except Exception as exc:
        return {'ok': False, 'connected': False, 'state': 'offline', 'last_error': str(exc)[:120]}


def send_whatsapp_via_bot(phone_digits, message_text, student_name=''):
    import json as _json
    import urllib.request as _urlreq
    import urllib.error as _urlerr
    wa_url = os.getenv('WA_BOT_URL', '').strip().rstrip('/')
    wa_sec = os.getenv('WA_BOT_SECRET', '').strip()
    if not wa_url:
        return False, 'External notification service not configured (set WA_BOT_URL).'
    payload = _json.dumps({
        'phone': phone_digits,
        'message': message_text,
        'student_name': student_name,
    }).encode('utf-8')
    req = _urlreq.Request(
        f'{wa_url}/send',
        data=payload,
        method='POST',
        headers={'Content-Type': 'application/json', 'X-WA-Secret': wa_sec},
    )
    try:
        with _urlreq.urlopen(req, timeout=18) as resp:
            res = _json.loads(resp.read().decode('utf-8'))
            if res.get('ok'):
                sender = (res.get('sender') or {}).get('phone') or 'bot'
                return True, f"Sent from +{sender} to {res.get('jid', phone_digits)}"
            return False, res.get('error') or 'Unknown WhatsApp error'
    except _urlerr.HTTPError as err:
        try:
            body = _json.loads(err.read().decode('utf-8'))
            return False, body.get('error') or f'HTTP {err.code}'
        except Exception:
            return False, f'WhatsApp HTTP {err.code}'
    except Exception as exc:
        return False, f'WhatsApp service unreachable: {str(exc)[:120]}'


@app.route('/api/advisor/morning_sessions', methods=['GET'])
@login_required
def advisor_morning_sessions_api():
    if current_user.role != 'advisor':
        return jsonify({'error': 'Advisor access required.'}), 403
    students = {s.id: s for s in assigned_students(current_user.id)}
    rows = MorningSession.query.filter_by(advisor_id=current_user.id).order_by(MorningSession.session_date.desc(), MorningSession.created_at.desc()).limit(60).all()
    return jsonify({
        'wa_status': wa_bot_status(),
        'items': [
            {
                'id': r.id,
                'student_id': r.student_id,
                'student_name': students[r.student_id].name if r.student_id in students else 'Student',
                'student_phone': students[r.student_id].phone if r.student_id in students else r.wa_phone,
                'session_date': r.session_date.strftime('%d %b %Y'),
                'session_iso': r.session_date.isoformat(),
                'session_type': r.session_type,
                'topic': r.topic,
                'notes': r.notes,
                'status': r.status,
                'wa_status': r.wa_status,
                'wa_detail': r.wa_detail,
            }
            for r in rows
        ],
    })


@app.route('/api/admin/live_summary', methods=['GET'])
@login_required
def admin_live_summary():
    if current_user.role != 'admin':
        return jsonify({'error': 'Admin access required.'}), 403
    advisors = User.query.filter_by(role='advisor').order_by(User.name.asc()).all()
    students = User.query.filter_by(role='student').order_by(User.name.asc()).all()
    adv_counts = dict(
        db.session.query(User.advisor_id, db.func.count(User.id))
        .filter(User.role == 'student', User.advisor_id.isnot(None))
        .group_by(User.advisor_id)
        .all()
    )
    pending_leaves = LeaveRequest.query.filter_by(status='Pending').order_by(LeaveRequest.created_at.desc()).all()
    pending_fees = FeeRecord.query.filter_by(status='Pending').all()
    user_names = {u.id: u.name for u in advisors + students}
    return jsonify({
        'active_accounts': User.query.filter_by(is_active=True).count(),
        'advisor_count': len(advisors),
        'active_advisors': sum(1 for a in advisors if a.is_active),
        'student_count': len(students),
        'active_students': sum(1 for s in students if s.is_active),
        'pending_leaves_count': len(pending_leaves),
        'pending_leaves': [
            {
                'id': l.id,
                'student_id': l.student_id,
                'student_name': user_names.get(l.student_id, f'Student #{l.student_id}'),
                'advisor_name': user_names.get(l.advisor_id, 'Unassigned'),
                'leave_type': l.leave_type,
                'dates': format_leave_dates(l),
                'reason': l.description,
            }
            for l in pending_leaves[:20]
        ],
        'pending_fees_count': len(pending_fees),
        'pending_fees_total': float(sum((f.amount or 0) + (f.fine or 0) for f in pending_fees)),
        'pending_fees': [
            {
                'id': f.id,
                'student_id': f.student_id,
                'student_name': user_names.get(f.student_id, f'Student #{f.student_id}'),
                'label': f.label,
                'amount': float((f.amount or 0) + (f.fine or 0)),
                'due_date': f.due_date.isoformat() if f.due_date else '',
            }
            for f in pending_fees[:25]
        ],
        'advisors': [
            {
                'id': a.id,
                'name': a.name,
                'email': a.email,
                'team_lead': a.branch or '',
                'active': bool(a.is_active),
                'student_count': adv_counts.get(a.id, 0),
            }
            for a in advisors
        ],
        'courses': [{'id': c.id, 'name': c.name} for c in Course.query.filter_by(is_active=True).all()],
    })


@app.route('/api/admin/lookup', methods=['GET'])
@login_required
def admin_lookup():
    if current_user.role != 'admin':
        return jsonify({'error': 'Admin access required.'}), 403
    q = request.args.get('q', '').strip().lower()
    role_filter = request.args.get('role', '').strip().lower()
    query = User.query.filter(User.role.in_(['student', 'advisor']))
    if role_filter in {'student', 'advisor'}:
        query = query.filter(User.role == role_filter)
    users = query.order_by(User.name.asc()).all()
    if q:
        users = [u for u in users if q in u.name.lower() or q in u.email.lower() or q in (u.batch or '').lower()]
    return jsonify({
        'users': [
            {
                'id': u.id,
                'name': u.name,
                'email': u.email,
                'role': u.role,
                'is_active': bool(u.is_active),
                'advisor_id': u.advisor_id,
                'course_id': u.course_id,
                'batch': u.batch or '',
            }
            for u in users[:30]
        ]
    })


@app.route('/api/lynx/bootstrap', methods=['GET'])
@login_required
def lynx_bootstrap():
    if current_user.role not in {'student', 'advisor', 'admin'}:
        return jsonify({'error': 'Lynx AI is available for Student, Advisor, and Admin accounts.'}), 403
    import json as _json
    import urllib.request as _urlreq
    import urllib.error as _urlerr
    lynx_url = os.getenv('LYNX_INTERNAL_URL', 'http://127.0.0.1:8001').rstrip('/') + '/api/auto_login'
    secret = os.getenv('LYNX_INTERNAL_SECRET', 'change-this-internal-secret')
    payload = _json.dumps({
        'cookies': dict(request.cookies),
        'role': current_user.role,
        'user_id': current_user.id,
        'name': current_user.name,
        'email': current_user.email,
    }).encode('utf-8')
    req = _urlreq.Request(
        lynx_url,
        data=payload,
        method='POST',
        headers={'Content-Type': 'application/json', 'X-Lynx-Internal-Secret': secret},
    )
    try:
        with _urlreq.urlopen(req, timeout=10) as resp:
            return jsonify(_json.loads(resp.read().decode('utf-8'))), 200
    except _urlerr.HTTPError as err:
        return jsonify({'error': f'Lynx auth failed ({err.code})'}), err.code
    except Exception:
        return jsonify({'error': 'Lynx AI service is starting up. Please try again in a moment.'}), 502


@app.route('/api/conversations', methods=['GET'])
@login_required
def conversations_overview():
    """Return only this advisor's roster summaries for live inbox updates."""
    if current_user.role != 'advisor':
        abort(403)
    summaries = []
    for student in assigned_students(current_user.id):
        last = Comment.query.filter_by(student_id=student.id, advisor_id=current_user.id).order_by(Comment.created_at.desc()).first()
        unread = Comment.query.filter_by(
            student_id=student.id, advisor_id=current_user.id, is_read=False
        ).filter(Comment.sender_id != current_user.id).count()
        summaries.append({
            'student_id': student.id,
            'name': student.name,
            'last_message': last.message[:180] if last else 'Start a conversation',
            'last_message_at': last.created_at.isoformat() if last and last.created_at else '',
            'last_message_time': format_ist_datetime(last.created_at, '%I:%M %p') if last else '',
            'unread': unread,
        })
    summaries.sort(key=lambda item: item['last_message_at'], reverse=True)
    return jsonify({'conversations': summaries})


@app.route('/api/conversations/<int:student_id>', methods=['GET', 'POST'])
@login_required
def conversation_api(student_id):
    # Private one-to-one thread between a student and their assigned advisor.
    if current_user.role == 'student':
        if student_id != current_user.id or not current_user.advisor_id:
            abort(403)
        student = current_user
        advisor = db.session.get(User, current_user.advisor_id)
        if not advisor or advisor.role != 'advisor':
            abort(403)
    elif current_user.role == 'advisor':
        student = student_in_scope(student_id)
        if not student:
            abort(403)
        advisor = current_user
    else:
        abort(403)

    query = Comment.query.filter_by(student_id=student.id, advisor_id=advisor.id)
    if request.method == 'GET':
        query.filter(Comment.sender_id != current_user.id, Comment.is_read.is_(False)).update({'is_read': True}, synchronize_session=False)
        db.session.commit()
        rows = query.order_by(Comment.created_at.desc()).limit(300).all()
        rows.reverse()  # keep the newest 300 messages in chronological display order
        payload = []
        for row in rows:
            sender = db.session.get(User, row.sender_id)
            payload.append({
                'id': row.id,
                'sender_id': row.sender_id,
                'sender_name': sender.name if sender else 'User',
                'message': row.message,
                'created_at': format_ist_datetime(row.created_at, '%I:%M %p'),
                'day_label': format_ist_datetime(row.created_at, '%A, %d %B %Y'),
                'mine': row.sender_id == current_user.id,
                'is_read': row.is_read,
            })
        return jsonify({'messages': payload, 'student_name': student.name, 'advisor_name': advisor.name})

    payload = request.get_json(silent=True) or {}
    message = str(payload.get('message', '')).strip()
    if not message:
        return jsonify({'error': 'Type a message before sending.'}), 400
    if len(message) > 5000:
        return jsonify({'error': 'Messages must be 5,000 characters or fewer.'}), 400
    row = Comment(student_id=student.id, advisor_id=advisor.id, sender_id=current_user.id, message=message)
    db.session.add(row)
    recipient_id = advisor.id if current_user.role == 'student' else student.id
    notify(recipient_id, 'New portal message', f'{current_user.name}: {message[:150]}')
    db.session.commit()
    return jsonify({'ok': True, 'id': row.id}), 201


@app.route('/<role>/<page>', methods=['GET', 'POST'])
@login_required
def portal(role, page):
    if role not in NAVIGATION:
        abort(404)
    if current_user.role != role:
        abort(403)
    if not current_user.is_active:
        logout_user()
        return redirect(url_for('home'))
    allowed_pages = {item[0] for item in NAVIGATION[role]}
    if page not in allowed_pages:
        abort(404)
    if current_user.must_change_password and page != 'settings':
        flash('Change your temporary password before continuing.', 'warning')
        return redirect(url_for('portal', role=role, page='settings'))

    if request.method == 'POST':
        try:
            process_action(role, page)
        except ValueError as error:
            db.session.rollback()
            flash(str(error), 'error')
        except Exception:
            db.session.rollback()
            app.logger.exception('Portal action failed')
            flash('Something went wrong while saving. Please check the information and try again.', 'error')
        return redirect(url_for('portal', role=role, page=page))

    data = {'students': [], 'courses': [], 'modules': [], 'lessons': []}
    if role == 'advisor':
        data['students'] = assigned_students(current_user.id)
    elif role == 'admin':
        data['students'] = User.query.filter_by(role='student').order_by(User.name.asc()).all()
        data['advisors'] = User.query.filter_by(role='advisor').order_by(User.name.asc()).all()
    data['courses'] = Course.query.filter_by(is_active=True).order_by(Course.id.asc()).all()

    if role == 'student':
        data['active_course'] = db.session.get(Course, current_user.course_id) if current_user.course_id else None
        data['enrollments'] = CourseEnrollment.query.filter_by(student_id=current_user.id).order_by(CourseEnrollment.sequence.asc()).all()
        data['enrollment_cards'] = [
            {'enrollment': row, 'course': db.session.get(Course, row.course_id)}
            for row in data['enrollments']
        ]
        data['course_modules'] = ordered_modules(current_user.course_id) if current_user.course_id else []
        module_ids_for_student = [module.id for module in data['course_modules']]
        data['module_lessons'] = {
            module.id: Lesson.query.filter_by(module_id=module.id).order_by(Lesson.position.asc()).all()
            for module in data['course_modules']
        }
        data['completed_module_ids'] = {
            row.module_id for row in ModuleCompletion.query.filter_by(student_id=current_user.id).all()
        }
        data['active_completed_module_ids'] = {
            row.module_id for row in ModuleCompletion.query.filter_by(student_id=current_user.id).all()
            if row.module_id in module_ids_for_student
        }
        data['completed_lesson_ids'] = {
            row.lesson_id for row in LessonProgress.query.filter_by(student_id=current_user.id, is_complete=True).all()
        }
        data['module_statuses'] = {}
        # A completed week unlocks the next week in sequence.
        previous_done = True
        for module in data['course_modules']:
            if module.id in data['completed_module_ids']:
                data['module_statuses'][module.id] = 'Completed'
            elif previous_done:
                data['module_statuses'][module.id] = 'Unlocked'
                previous_done = False
            else:
                data['module_statuses'][module.id] = 'Locked'
        current_progress = sum(1 for module in data['course_modules'] if module.id in data['completed_module_ids'])
        data['course_progress'] = round(current_progress / max(len(data['course_modules']), 1) * 100)
        all_attendance = Attendance.query.filter_by(student_id=current_user.id).order_by(Attendance.attendance_date.asc()).all()
        data['attendance_total'] = len(all_attendance)
        data['present_total'] = sum(1 for row in all_attendance if row.status == 'Present')
        data['attendance_rate'] = round(sum(1 for row in all_attendance if row.status in {'Present', 'Late', 'Half Day', 'Excused'}) / max(len(all_attendance), 1) * 100)
        data['attendance_counts'] = {
            status: sum(1 for row in all_attendance if row.status == status)
            for status in ['Present', 'Late', 'Half Day', 'Excused', 'Absent']
        }
        data['monthly_attendance'] = []
        for month_offset in range(5, -1, -1):
            month_start = (india_today().replace(day=1) - timedelta(days=month_offset * 30)).replace(day=1)
            month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
            month_rows = [row for row in all_attendance if month_start <= row.attendance_date <= month_end]
            rate = round(sum(1 for row in month_rows if row.status in {'Present', 'Late', 'Half Day', 'Excused'}) / max(len(month_rows), 1) * 100)
            data['monthly_attendance'].append({'label': month_start.strftime('%b'), 'rate': rate, 'count': len(month_rows)})
        data['review_chart'] = Review.query.filter_by(student_id=current_user.id).order_by(Review.review_date.asc()).all()
        data['review_average'] = round(sum(row.percentage for row in data['review_chart']) / max(len(data['review_chart']), 1), 1)
        data['pending_fee_total'] = sum((fee.amount for fee in FeeRecord.query.filter_by(student_id=current_user.id, status='Pending').all()), Decimal('0'))
        data['paid_fee_total'] = sum((fee.amount for fee in FeeRecord.query.filter_by(student_id=current_user.id, status='Paid').all()), Decimal('0'))
        if current_user.created_at:
            joined = current_user.created_at.date()
            today = india_today()
            full_months = (today.year - joined.year) * 12 + today.month - joined.month - (today.day < joined.day)
            data['program_month'] = min(10, max(1, full_months))
        else:
            data['program_month'] = 1

    if page == 'dashboard':
        if role == 'student':
            data['attendance'] = Attendance.query.filter_by(student_id=current_user.id).order_by(Attendance.attendance_date.desc()).limit(7).all()
            data['reviews'] = Review.query.filter_by(student_id=current_user.id).order_by(Review.review_date.desc()).limit(6).all()
            data['tasks'] = Task.query.filter_by(student_id=current_user.id).order_by(Task.created_at.desc()).limit(5).all()
            data['leaves'] = LeaveRequest.query.filter_by(student_id=current_user.id).order_by(LeaveRequest.created_at.desc()).limit(4).all()
            data['fees'] = FeeRecord.query.filter_by(student_id=current_user.id).order_by(FeeRecord.due_date.asc()).all()
            student_session_ids = [row.session_id for row in SoftSkillAttendance.query.filter_by(student_id=current_user.id).all()]
            data['sessions'] = SoftSkillSession.query.filter(SoftSkillSession.id.in_(student_session_ids), SoftSkillSession.starts_at >= datetime.utcnow()).order_by(SoftSkillSession.starts_at.asc()).limit(4).all() if student_session_ids else []
            data['attendance_total'] = data.get('attendance_total', Attendance.query.filter_by(student_id=current_user.id).count())
            data['present_total'] = data.get('present_total', Attendance.query.filter_by(student_id=current_user.id, status='Present').count())
            data['recent_reviews'] = Review.query.filter_by(student_id=current_user.id).order_by(Review.review_date.desc()).limit(6).all()
            data['pending_tasks_count'] = Task.query.filter(Task.student_id == current_user.id, Task.status.in_(['Pending', 'In Progress'])).count()
            data['submitted_tasks_count'] = Task.query.filter_by(student_id=current_user.id, status='Submitted').count()
            data['pending_leaves_count'] = LeaveRequest.query.filter_by(student_id=current_user.id, status='Pending').count()
            data['next_review'] = ScheduledReview.query.filter_by(student_id=current_user.id, status='Scheduled').order_by(ScheduledReview.scheduled_date.asc()).first()
            data['next_morning'] = MorningSession.query.filter(MorningSession.student_id == current_user.id, MorningSession.status == 'Assigned', MorningSession.session_date >= india_today()).order_by(MorningSession.session_date.asc()).first()
            data['live_tracking'] = student_live_tracking_data(current_user)
        elif role == 'advisor':
            ids = [s.id for s in data['students']]
            data['live_presence'] = [simulated_presence(student) for student in data['students']] if app.config['DEMO_MODE'] else []
            data['student_count'] = len(ids)
            data['pending_leaves'] = LeaveRequest.query.filter_by(advisor_id=current_user.id, status='Pending').count()
            data['tasks_to_review'] = Task.query.filter_by(advisor_id=current_user.id, status='Submitted').count()
            data['recent_leaves'] = LeaveRequest.query.filter_by(advisor_id=current_user.id).order_by(LeaveRequest.created_at.desc()).limit(5).all()
            data['recent_tasks'] = Task.query.filter_by(advisor_id=current_user.id).order_by(Task.created_at.desc()).limit(5).all()
            data['recent_reviews'] = Review.query.filter_by(advisor_id=current_user.id).order_by(Review.created_at.desc()).limit(5).all()
            data['review_count'] = Review.query.filter(Review.student_id.in_(ids)).count() if ids else 0
            data['submitted_feedback'] = FeedbackAssignment.query.filter(FeedbackAssignment.student_id.in_(ids), FeedbackAssignment.status == 'Completed').count() if ids else 0
            data['student_snapshots'] = []
            for student in data['students']:
                enrollment = enrollment_for(student.id, student.course_id) if student.course_id else None
                module_list = ordered_modules(student.course_id) if student.course_id else []
                module_ids = [module.id for module in module_list]
                completed_modules = ModuleCompletion.query.filter(
                    ModuleCompletion.student_id == student.id,
                    ModuleCompletion.module_id.in_(module_ids),
                ).count() if module_ids else 0
                student_reviews = Review.query.filter_by(student_id=student.id).order_by(Review.review_date.desc()).all()
                data['student_snapshots'].append({
                    'student': student, 'course': db.session.get(Course, student.course_id) if student.course_id else None,
                    'progress': round(completed_modules / max(len(module_list), 1) * 100),
                    'latest_review': student_reviews[0] if student_reviews else None,
                    'pending_leave': LeaveRequest.query.filter_by(student_id=student.id, status='Pending').count(),
                })
        else:
            data['advisor_count'] = User.query.filter_by(role='advisor').count()
            data['student_count'] = User.query.filter_by(role='student').count()
            data['pending_leaves'] = LeaveRequest.query.filter_by(status='Pending').count()
            data['course_count'] = Course.query.count()
            data['pending_fees_total'] = db.session.query(db.func.coalesce(db.func.sum(FeeRecord.amount + FeeRecord.fine), 0)).filter_by(status='Pending').scalar()
            data['recent_advisors'] = User.query.filter_by(role='advisor').order_by(User.created_at.desc()).limit(5).all()
            data['recent_students'] = User.query.filter_by(role='student').order_by(User.created_at.desc()).limit(5).all()
            data['active_account_count'] = User.query.filter_by(is_active=True).count()
            data['fee_pending_count'] = FeeRecord.query.filter_by(status='Pending').count()
            all_demo_students = User.query.filter_by(role='student', is_active=True).order_by(User.created_at.asc()).limit(12).all()
            data['live_presence'] = [simulated_presence(student) for student in all_demo_students] if app.config['DEMO_MODE'] else []

    elif page == 'students':
        if role == 'advisor':
            data['students'] = assigned_students(current_user.id)
        else:
            data['students'] = User.query.filter_by(role='student').order_by(User.name.asc()).all()
        course_modules_map = {}
        for mod in Module.query.all():
            course_modules_map.setdefault(mod.course_id, []).append(mod.id)
        student_ids = [s.id for s in data['students']]
        comp_rows = (
            db.session.query(ModuleCompletion.student_id, ModuleCompletion.module_id)
            .filter(ModuleCompletion.student_id.in_(student_ids)).all()
            if student_ids else []
        )
        comp_by_student = {}
        for sid, mid in comp_rows:
            comp_by_student.setdefault(sid, set()).add(mid)
        data['student_rows'] = []
        for student in data['students']:
            mod_ids = course_modules_map.get(student.course_id, []) if student.course_id else []
            done = len(comp_by_student.get(student.id, set()).intersection(mod_ids)) if mod_ids else 0
            data['student_rows'].append({'student': student, 'progress': round(done / max(len(mod_ids), 1) * 100)})

    elif page == 'advisors':
        if role != 'admin':
            abort(403)
        data['advisors'] = User.query.filter_by(role='advisor').order_by(User.created_at.desc()).all()

    elif page == 'courses':
        if role == 'student':
            data['assigned_course'] = data.get('active_course')
            data['modules'] = data.get('course_modules', [])
            data['lessons'] = [lesson for items in data.get('module_lessons', {}).values() for lesson in items]
        else:
            data['modules'] = Module.query.order_by(Module.course_id.asc(), Module.position.asc()).all()
            data['lessons'] = Lesson.query.order_by(Lesson.module_id.asc(), Lesson.position.asc()).all()
            data['course_summaries'] = []
            for course in data['courses']:
                module_list = ordered_modules(course.id)
                data['course_summaries'].append({'course': course, 'modules': module_list,
                                                 'lessons': sum(Lesson.query.filter_by(module_id=m.id).count() for m in module_list)})

    elif page == 'attendance':
        if role == 'student':
            data['attendance_rows'] = Attendance.query.filter_by(student_id=current_user.id).order_by(Attendance.attendance_date.desc()).all()
            data['leave_rows'] = LeaveRequest.query.filter_by(student_id=current_user.id).order_by(LeaveRequest.created_at.desc()).all()
            calendar_events = {}
            for item in data['attendance_rows']:
                if item.status in {'Absent', 'Unexcused'}:
                    key = item.attendance_date.isoformat()
                    calendar_events[key] = {
                        'kind': 'absent',
                        'label': 'Absent',
                        'title': f'Absent{": " + item.remarks if item.remarks else ""}',
                    }
            for leave in data['leave_rows']:
                if leave.status not in {'Pending', 'Approved'}:
                    continue
                kind = 'leave-pending' if leave.status == 'Pending' else 'leave-approved'
                for day in selected_leave_dates(leave):
                    key = day.isoformat()
                    if key not in calendar_events or leave.status == 'Pending':
                        ev = {
                            'kind': kind,
                            'label': leave.status,
                            'title': f'{leave.leave_type} leave ({leave.status})',
                        }
                        if leave.status == 'Pending':
                            ev.update({
                                'leave_id': leave.id,
                                'leave_type': leave.leave_type,
                                'reason': leave.description,
                                'dates_label': format_leave_dates(leave),
                            })
                        calendar_events[key] = ev
            data['calendar_events'] = calendar_events
        else:
            if role == 'admin':
                data['attendance_rows'] = Attendance.query.order_by(Attendance.attendance_date.desc()).limit(100).all()
            else:
                ids = [s.id for s in data['students']]
                data['attendance_rows'] = Attendance.query.filter(Attendance.student_id.in_(ids)).order_by(Attendance.attendance_date.desc()).limit(100).all() if ids else []

    elif page == 'leave':
        if role == 'student':
            data['leave_rows'] = LeaveRequest.query.filter_by(student_id=current_user.id).order_by(LeaveRequest.created_at.desc()).all()
        elif role == 'advisor':
            ids = [s.id for s in data['students']]
            data['leave_rows'] = LeaveRequest.query.filter(LeaveRequest.student_id.in_(ids)).order_by(LeaveRequest.created_at.desc()).all() if ids else []
        else:
            data['leave_rows'] = LeaveRequest.query.order_by(LeaveRequest.created_at.desc()).all()

    elif page == 'tasks':
        if role == 'student':
            data['task_rows'] = Task.query.filter_by(student_id=current_user.id).order_by(Task.created_at.desc()).all()
        elif role == 'advisor':
            ids = [s.id for s in data['students']]
            data['task_rows'] = Task.query.filter(Task.student_id.in_(ids)).order_by(Task.created_at.desc()).all() if ids else []
        else:
            data['task_rows'] = Task.query.order_by(Task.created_at.desc()).limit(100).all()

    elif page == 'reviews':
        if role == 'student':
            data['review_rows'] = Review.query.filter_by(student_id=current_user.id).order_by(Review.review_date.desc()).all()
            data['review_average'] = round(sum(row.percentage for row in data['review_rows']) / max(len(data['review_rows']), 1), 1)
            data['next_review'] = ScheduledReview.query.filter_by(student_id=current_user.id, status='Scheduled').order_by(ScheduledReview.scheduled_date.asc()).first()
        elif role == 'advisor':
            ids = [s.id for s in data['students']]
            data['review_rows'] = Review.query.filter(Review.student_id.in_(ids)).order_by(Review.review_date.desc()).all() if ids else []
            data['scheduled_reviews'] = ScheduledReview.query.filter_by(advisor_id=current_user.id).order_by(ScheduledReview.scheduled_date.asc()).all()
        else:
            data['review_rows'] = Review.query.order_by(Review.review_date.desc()).limit(100).all()

    elif page == 'feedback':
        if role == 'student':
            data['feedback_rows'] = FeedbackAssignment.query.filter_by(student_id=current_user.id).order_by(FeedbackAssignment.created_at.desc()).all()
        elif role == 'advisor':
            ids = [s.id for s in data['students']]
            data['feedback_rows'] = FeedbackAssignment.query.filter(FeedbackAssignment.student_id.in_(ids)).order_by(FeedbackAssignment.created_at.desc()).all() if ids else []
        else:
            data['feedback_rows'] = FeedbackAssignment.query.order_by(FeedbackAssignment.created_at.desc()).limit(100).all()

    elif page == 'soft-skills':
        if role == 'student':
            data['soft_rows'] = SoftSkillAttendance.query.filter_by(student_id=current_user.id).order_by(SoftSkillAttendance.id.desc()).all()
            data['sessions'] = [db.session.get(SoftSkillSession, row.session_id) for row in data['soft_rows']]
            data['session_pairs'] = list(zip(data['sessions'], data['soft_rows']))
            assigned_session_ids = [row.session_id for row in data['soft_rows']]
            now_ist_naive = datetime.now(ZoneInfo('Asia/Kolkata')).replace(tzinfo=None)
            data['upcoming_sessions'] = SoftSkillSession.query.filter(SoftSkillSession.id.in_(assigned_session_ids), SoftSkillSession.starts_at >= now_ist_naive).order_by(SoftSkillSession.starts_at.asc()).all() if assigned_session_ids else []
            if not data['upcoming_sessions'] and current_user.advisor_id:
                data['upcoming_sessions'] = SoftSkillSession.query.filter(SoftSkillSession.advisor_id == current_user.advisor_id, SoftSkillSession.starts_at >= now_ist_naive).order_by(SoftSkillSession.starts_at.asc()).all()
        else:
            if role == 'advisor':
                data['sessions'] = SoftSkillSession.query.filter_by(advisor_id=current_user.id).order_by(SoftSkillSession.starts_at.desc()).all()
            else:
                data['sessions'] = SoftSkillSession.query.order_by(SoftSkillSession.starts_at.desc()).all()
            if role == 'advisor':
                session_ids = [session.id for session in data['sessions']]
                ids = [s.id for s in data['students']]
                data['soft_rows'] = SoftSkillAttendance.query.filter(SoftSkillAttendance.session_id.in_(session_ids), SoftSkillAttendance.student_id.in_(ids)).order_by(SoftSkillAttendance.id.desc()).all() if session_ids and ids else []
            else:
                data['soft_rows'] = SoftSkillAttendance.query.order_by(SoftSkillAttendance.id.desc()).limit(150).all()

    elif page == 'morning':
        if role != 'advisor':
            abort(403)
        today_ist = india_today()
        month_start = today_ist.replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        data['tomorrow_iso'] = (today_ist + timedelta(days=1)).isoformat()
        data['month_label'] = today_ist.strftime('%B %Y')
        data['wa_status'] = wa_bot_status()
        data['morning_rows'] = MorningSession.query.filter_by(advisor_id=current_user.id).order_by(MorningSession.session_date.desc(), MorningSession.created_at.desc()).limit(100).all()
        all_student_ids = [s.id for s in data['students']]
        month_rows = (
            MorningSession.query.filter(
                MorningSession.advisor_id == current_user.id,
                MorningSession.student_id.in_(all_student_ids),
                MorningSession.session_date >= month_start,
                MorningSession.session_date < next_month,
                MorningSession.status != 'Cancelled',
            ).all()
            if all_student_ids else []
        )
        month_map = {}
        for mr in month_rows:
            month_map.setdefault(mr.student_id, []).append(mr)
        data['morning_roster'] = []
        for s in data['students']:
            m_items = sorted(month_map.get(s.id, []), key=lambda x: x.session_date, reverse=True)
            data['morning_roster'].append({
                'student': s,
                'phone': (s.phone or '').strip(),
                'has_phone': bool(normalize_whatsapp_phone(s.phone)),
                'month_count': len(m_items),
                'last_entry': m_items[0] if m_items else None,
            })

    elif page == 'fees':
        if role == 'student':
            data['fee_rows'] = FeeRecord.query.filter_by(student_id=current_user.id).order_by(FeeRecord.due_date.asc()).all()
            data['receipts'] = [fee for fee in data['fee_rows'] if fee.status == 'Paid']
        elif role == 'advisor':
            ids = [s.id for s in data['students']]
            data['fee_rows'] = FeeRecord.query.filter(FeeRecord.student_id.in_(ids)).order_by(FeeRecord.due_date.asc()).all() if ids else []
        else:
            data['fee_rows'] = FeeRecord.query.order_by(FeeRecord.due_date.asc()).limit(200).all()

    elif page == 'leaderboard':
        ranked = User.query.filter_by(role='student', is_active=True).all()
        rows = []
        for student in ranked:
            total = sum(review.total_score for review in Review.query.filter_by(student_id=student.id).all())
            rows.append({'student': student, 'points': round(total, 1)})
        data['leaderboard_rows'] = sorted(rows, key=lambda row: row['points'], reverse=True)

    elif page == 'profile':
        data['advisor'] = current_user.advisor
        data['course'] = current_user.course
        data['receipts'] = FeeRecord.query.filter_by(student_id=current_user.id, status='Paid').order_by(FeeRecord.paid_at.desc()).all()

    elif page == 'notifications':
        data['notification_rows'] = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(100).all()

    elif page == 'messages':
        data['comment_rows'] = []
        data['active_student'] = None
        data['chat_students'] = []
        if role == 'advisor':
            students = data['students']
            selected_id = request.args.get('student_id', type=int)
            active = next((student for student in students if student.id == selected_id), None) if selected_id else (students[0] if students else None)
            if selected_id and active is None:
                abort(403)
            data['active_student'] = active
            for student in students:
                last = Comment.query.filter_by(student_id=student.id, advisor_id=current_user.id).order_by(Comment.created_at.desc()).first()
                unread = Comment.query.filter_by(student_id=student.id, advisor_id=current_user.id, is_read=False).filter(Comment.sender_id != current_user.id).count()
                data['chat_students'].append({'student': student, 'last_message': last, 'unread': unread})
            if active:
                data['comment_rows'] = Comment.query.filter_by(student_id=active.id, advisor_id=current_user.id).order_by(Comment.created_at.desc()).limit(200).all()[::-1]
        elif role == 'student':
            advisor = current_user.advisor
            if not advisor:
                data['chat_unavailable'] = True
            else:
                data['active_student'] = current_user
                data['comment_rows'] = Comment.query.filter_by(student_id=current_user.id, advisor_id=advisor.id).order_by(Comment.created_at.desc()).limit(200).all()[::-1]
        else:
            abort(403)

    elif page == 'career':
        if role != 'student':
            abort(403)

    elif page == 'settings':
        pass

    return render_template(
        'portal.html', role=role, page=page, page_title=PAGE_NAMES.get(page, page.title()),
        nav_items=NAVIGATION[role], data=data,
    )


@app.route('/download/<kind>/<int:item_id>')
@login_required
def download_file(kind, item_id):
    filename = ''
    if kind == 'leave':
        leave = db.session.get(LeaveRequest, item_id)
        if not leave:
            abort(404)
        allowed = current_user.role == 'admin' or current_user.id == leave.student_id or (current_user.role == 'advisor' and current_user.id == leave.advisor_id)
        if not allowed:
            abort(403)
        filename = leave.attachment
    elif kind == 'resume':
        user = db.session.get(User, item_id)
        if not user:
            abort(404)
        allowed = current_user.role == 'admin' or current_user.id == user.id or (current_user.role == 'advisor' and user.advisor_id == current_user.id)
        if not allowed:
            abort(403)
        filename = user.resume_filename
    else:
        abort(404)
    if not filename or not (UPLOAD_DIR / filename).is_file():
        abort(404)
    return send_from_directory(UPLOAD_DIR, filename, as_attachment=True)


@app.errorhandler(403)
def forbidden(_error):
    return render_template('error.html', code=403, message='You do not have permission to view this page.'), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template('error.html', code=404, message='The page you requested could not be found.'), 404


@app.errorhandler(CSRFError)
def csrf_error(_error):
    return render_template('error.html', code=400, message='Your form session expired. Go back, refresh the page and try again.'), 400


@app.errorhandler(413)
def too_large(_error):
    flash('That upload is too large. Maximum file size is 10 MB.', 'error')
    return redirect(request.referrer or url_for('home'))


with app.app_context():
    # Create base tables, then apply additive migrations before demo seeding uses new columns.
    db.create_all()
    from sqlalchemy import inspect, text
    migrations = {
        'review': {
            'reviewer_feedback': "TEXT DEFAULT ''",
            'reviewer_name': "VARCHAR(120) DEFAULT 'Subject Reviewer'",
            'reviewer_role': "VARCHAR(120) DEFAULT 'Subject Reviewer'",
        },
        'comment': {'is_read': 'BOOLEAN DEFAULT FALSE NOT NULL'},
        'leave_request': {'selected_dates': "TEXT DEFAULT ''"},
        'user': {'demo_seed_version': 'INTEGER DEFAULT 0 NOT NULL'},
    }
    with db.engine.begin() as connection:
        for table_name, additions in migrations.items():
            current_columns = {column['name'] for column in inspect(db.engine).get_columns(table_name)}
            for column_name, ddl in additions.items():
                if column_name not in current_columns:
                    connection.execute(text(f'ALTER TABLE \"{table_name}\" ADD COLUMN {column_name} {ddl}'))
    from demo_seed import seed_demo_data
    seed_demo_data(include_demo=app.config['DEMO_MODE'])


if __name__ == '__main__':
    # Development server only. Use the included Waitress command for a VPS deployment.
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', '5000')), debug=os.getenv('FLASK_DEBUG', 'false').lower() == 'true')
