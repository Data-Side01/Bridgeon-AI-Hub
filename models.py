from datetime import datetime, date
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)  # admin, advisor, student
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    must_change_password = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    demo_seed_version = db.Column(db.Integer, default=0, nullable=False)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), index=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    batch = db.Column(db.String(40), default='')
    phone = db.Column(db.String(40), default='')
    branch = db.Column(db.String(100), default='')
    qualification = db.Column(db.String(120), default='')
    guardian_name = db.Column(db.String(120), default='')
    guardian_phone = db.Column(db.String(40), default='')
    address = db.Column(db.String(250), default='')
    github = db.Column(db.String(180), default='')
    linkedin = db.Column(db.String(180), default='')
    leetcode = db.Column(db.String(180), default='')
    resume_filename = db.Column(db.String(255), default='')

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def course(self):
        if self.course_id:
            return db.session.get(Course, self.course_id)
        return None

    @property
    def advisor(self):
        if self.advisor_id:
            return db.session.get(User, self.advisor_id)
        return None


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), unique=True, nullable=False)
    description = db.Column(db.Text, default='')
    duration = db.Column(db.String(80), default='')
    course_type = db.Column(db.String(40), default='Offline')
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Module(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, default='')
    position = db.Column(db.Integer, default=1)


class Lesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.Integer, db.ForeignKey('module.id'), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, default='')
    resource_url = db.Column(db.String(500), default='')
    position = db.Column(db.Integer, default=1)


class LessonProgress(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey('lesson.id'), nullable=False, index=True)
    is_complete = db.Column(db.Boolean, default=True, nullable=False)
    completed_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint('student_id', 'lesson_id', name='unique_student_lesson_progress'),)


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    attendance_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(30), default='Present')
    check_in = db.Column(db.String(20), default='')
    check_out = db.Column(db.String(20), default='')
    work_minutes = db.Column(db.Integer, default=0)
    remarks = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint('student_id', 'attendance_date', name='unique_student_attendance_day'),)


class LeaveRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    leave_type = db.Column(db.String(30), nullable=False)
    description = db.Column(db.Text, nullable=False)
    attachment = db.Column(db.String(255), default='')
    status = db.Column(db.String(20), default='Pending', index=True)
    advisor_note = db.Column(db.Text, default='')
    selected_dates = db.Column(db.Text, default='')  # comma-separated ISO dates; supports non-contiguous leave days
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, default='')
    due_date = db.Column(db.Date)
    status = db.Column(db.String(30), default='Pending', index=True)
    repository_url = db.Column(db.String(500), default='')
    submission_note = db.Column(db.Text, default='')
    advisor_feedback = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    submitted_at = db.Column(db.DateTime)


class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    week = db.Column(db.String(30), default='')
    review_date = db.Column(db.Date, default=date.today)
    technical_score = db.Column(db.Float, default=0)
    task_score = db.Column(db.Float, default=0)
    attendance_score = db.Column(db.Float, default=0)
    discipline_score = db.Column(db.Float, default=0)
    remarks = db.Column(db.Text, default='')
    reviewer_feedback = db.Column(db.Text, default='')
    reviewer_name = db.Column(db.String(120), default='Subject Reviewer')
    reviewer_role = db.Column(db.String(120), default='Subject Reviewer')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def total_score(self):
        return round(self.technical_score + self.task_score + self.attendance_score + self.discipline_score, 2)

    @property
    def percentage(self):
        return round(self.total_score / 40 * 100, 1)


class FeedbackAssignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, default='')
    due_date = db.Column(db.Date)
    status = db.Column(db.String(30), default='Pending')
    response = db.Column(db.Text, default='')
    submitted_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SoftSkillSession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    category = db.Column(db.String(80), default='Soft skill')
    starts_at = db.Column(db.DateTime, nullable=False)
    location = db.Column(db.String(120), default='')
    trainer = db.Column(db.String(120), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SoftSkillAttendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('soft_skill_session.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default='Absent')
    remarks = db.Column(db.Text, default='')
    __table_args__ = (db.UniqueConstraint('session_id', 'student_id', name='unique_soft_attendance'),)


class FeeRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    label = db.Column(db.String(180), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    due_date = db.Column(db.Date)
    fine = db.Column(db.Numeric(10, 2), default=0)
    status = db.Column(db.String(20), default='Pending')
    receipt_number = db.Column(db.String(80), default='')
    paid_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, default='')
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class CourseEnrollment(db.Model):
    """A student's ordered journey through courses, with explicit unlock states."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False, index=True)
    sequence = db.Column(db.Integer, nullable=False, default=1)
    status = db.Column(db.String(20), nullable=False, default='Locked', index=True)
    assigned_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    __table_args__ = (db.UniqueConstraint('student_id', 'course_id', name='unique_student_course_enrollment'),)


class ModuleCompletion(db.Model):
    """A week is completed only after all of its daily lessons are done."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    module_id = db.Column(db.Integer, db.ForeignKey('module.id'), nullable=False, index=True)
    completed_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (db.UniqueConstraint('student_id', 'module_id', name='unique_student_module_completion'),)


class ScheduledReview(db.Model):
    """Upcoming / assigned weekly reviews scheduled by an advisor for a student."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    week = db.Column(db.String(40), default='')
    scheduled_date = db.Column(db.Date, nullable=False, index=True)
    reviewer_name = db.Column(db.String(120), default='Subject Reviewer')
    reviewer_role = db.Column(db.String(120), default='Subject Reviewer')
    notes = db.Column(db.Text, default='')
    status = db.Column(db.String(20), default='Scheduled', nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class MorningSession(db.Model):
    """Daily morning speaking/presentation activity assigned to 1+ students with WhatsApp reminders."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    advisor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    session_date = db.Column(db.Date, nullable=False, index=True)
    session_type = db.Column(db.String(60), default='Topic Presentation', nullable=False)
    topic = db.Column(db.String(200), nullable=False)
    notes = db.Column(db.Text, default='')
    status = db.Column(db.String(30), default='Assigned', nullable=False, index=True)
    wa_phone = db.Column(db.String(40), default='')
    wa_status = db.Column(db.String(30), default='Pending', nullable=False)
    wa_detail = db.Column(db.String(255), default='')
    wa_sent_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
