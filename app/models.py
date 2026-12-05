from datetime import datetime, timedelta
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, login_manager


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    user_type = db.Column(db.String(20), nullable=False)  # admin/teacher/student
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    created_exams = db.relationship(
        "Exam",
        foreign_keys="Exam.creator_id",
        back_populates="creator",
        lazy="dynamic",
        overlaps="exams_created",
    )
    exam_attempts = db.relationship("ExamAttempt", backref="student", lazy="dynamic")
    exam_reviews = db.relationship(
        "ExamReview",
        foreign_keys="ExamReview.student_id",
        backref=db.backref("reviewer", lazy="joined"),
        lazy="dynamic",
    )
    notifications = db.relationship(
        "Notification",
        foreign_keys="Notification.user_id",
        backref=db.backref("notification_user", lazy="joined"),
        lazy="dynamic",
    )
    security_logs = db.relationship("SecurityLog", backref="user", lazy="dynamic")
    owned_groups = db.relationship(
        "Group",
        foreign_keys="Group.teacher_id",
        back_populates="teacher",
        lazy="dynamic",
        overlaps="owned_classes",
    )
    joined_groups = db.relationship(
        "Group",
        secondary="group_membership",
        back_populates="students",
        lazy="dynamic",
        overlaps="enrolled_groups",
    )

    @property
    def enrolled_students_count(self):
        """Get total number of students enrolled in teacher's classes"""
        if not self.is_teacher():
            return 0

        # Get unique student count across all owned groups
        from sqlalchemy import func

        result = (
            db.session.query(func.count(func.distinct(GroupMembership.user_id)))
            .join(Group, Group.id == GroupMembership.group_id)
            .filter(Group.teacher_id == self.id)
            .scalar()
        )

        return result or 0

    @property
    def pending_reviews_count(self):
        """Get number of exam attempts awaiting grading"""
        if not self.is_teacher():
            return 0

        # Get count of ungraded but completed attempts for exams created by this teacher
        from app.models import ExamAttempt, Exam

        return (
            ExamAttempt.query.join(Exam, ExamAttempt.exam_id == Exam.id)
            .filter(
                Exam.creator_id == self.id,
                ExamAttempt.is_completed.is_(True),
                ExamAttempt.is_graded.is_(False),
            )
            .count()
        )

    def set_password(self, password):
        # Using PBKDF2-SHA256 as specified
        self.password_hash = generate_password_hash(password, method="pbkdf2:sha256")

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_teacher(self):
        return self.user_type == "teacher"

    def is_student(self):
        return self.user_type == "student"

    def is_admin(self):
        return self.user_type == "admin"

    def is_super_admin(self):
        """Check if user is a super admin - only user ID 1 or specific admin accounts"""
        return self.user_type == "admin" and (
            self.id == 1 or self.username == "superadmin"
        )


class Exam(db.Model):
    __tablename__ = "exams"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=True)
    time_limit_minutes = db.Column(db.Integer, nullable=False)
    creator_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    group_id = db.Column(
        db.Integer, db.ForeignKey("groups.id")
    )  # Optional group association
    is_published = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Availability settings
    available_from = db.Column(
        db.DateTime, nullable=True
    )  # When the exam becomes available
    available_until = db.Column(db.DateTime, nullable=True)  # When the exam expires

    # Security settings
    require_lockdown = db.Column(db.Boolean, default=True)  # Require secure browser
    allow_calculator = db.Column(db.Boolean, default=False)
    allow_scratch_pad = db.Column(db.Boolean, default=True)
    randomize_questions = db.Column(db.Boolean, default=True)
    one_question_at_time = db.Column(db.Boolean, default=False)
    prevent_copy_paste = db.Column(db.Boolean, default=True)
    require_webcam = db.Column(db.Boolean, default=False)
    max_warnings = db.Column(
        db.Integer, default=3
    )  # Max number of warnings before auto-flagging

    # Relationships with proper overlaps
    creator = db.relationship(
        "User",
        back_populates="created_exams",
        foreign_keys=[creator_id],
        overlaps="exams_created",
    )
    group = db.relationship(
        "Group", back_populates="exams", foreign_keys=[group_id], overlaps="class_group"
    )
    questions = db.relationship(
        "Question", backref="exam", lazy="dynamic", cascade="all, delete-orphan"
    )
    attempts = db.relationship(
        "ExamAttempt", backref="exam", lazy="dynamic", cascade="all, delete-orphan"
    )
    reviews = db.relationship("ExamReview", backref="exam", lazy="dynamic")

    def get_average_rating(self):
        """Calculate the average rating for this exam based on student reviews"""
        reviews = self.reviews.all()
        if not reviews:
            return None

        total = sum(review.rating for review in reviews)
        return round(total / len(reviews), 1)

    def is_active(self):
        """Check if the exam is currently active (within the available time window)"""
        now = datetime.utcnow()
        if not self.available_from or not self.available_until:
            return self.is_published
        return self.is_published and self.available_from <= now <= self.available_until

    def is_upcoming(self):
        """Check if the exam is scheduled for a future date"""
        now = datetime.utcnow()
        if not self.available_from:
            return False
        return self.is_published and self.available_from > now

    @property
    def start_time(self):
        """Alias for available_from for template compatibility"""
        return self.available_from

    @property
    def end_time(self):
        """Alias for available_until for template compatibility"""
        return self.available_until


class Question(db.Model):
    __tablename__ = "questions"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    question_type = db.Column(db.String(20), nullable=False)  # mcq/code/text
    points = db.Column(db.Integer, nullable=False, default=1)
    order = db.Column(db.Integer, nullable=False, default=0)

    # Relationships
    options = db.relationship(
        "QuestionOption",
        backref="question",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    answers = db.relationship("Answer", backref="question", lazy="dynamic")


class QuestionOption(db.Model):
    __tablename__ = "question_options"

    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("questions.id"), nullable=False)
    option_text = db.Column(db.Text, nullable=False)
    is_correct = db.Column(db.Boolean, default=False)
    order = db.Column(db.Integer, nullable=False, default=0)


class ExamAttempt(db.Model):
    __tablename__ = "exam_attempts"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)
    is_completed = db.Column(db.Boolean, default=False)
    is_graded = db.Column(db.Boolean, default=False)
    score = db.Column(db.DECIMAL(5, 2), nullable=True)

    # Security Monitoring
    browser_fingerprint = db.Column(db.String(255), nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    screen_resolution = db.Column(db.String(20), nullable=True)
    window_switches = db.Column(db.Integer, default=0)
    focus_losses = db.Column(db.Integer, default=0)
    warning_count = db.Column(db.Integer, default=0)
    last_check_time = db.Column(db.DateTime, nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=True)
    environment_verified = db.Column(db.Boolean, default=False)
    submission_ip = db.Column(db.String(45), nullable=True)  # IP at submission time
    submission_location = db.Column(
        db.String(100), nullable=True
    )  # Geolocation at submission
    time_zone = db.Column(db.String(50), nullable=True)  # Student's timezone

    # Browser State
    is_fullscreen = db.Column(db.Boolean, default=False)
    secure_browser_active = db.Column(db.Boolean, default=False)
    webcam_active = db.Column(db.Boolean, default=False)
    screen_share_active = db.Column(db.Boolean, default=False)

    # Event Logs with size limits and structure validation
    security_events = db.Column(db.JSON, nullable=True)
    browser_events = db.Column(db.JSON, nullable=True)
    warning_events = db.Column(db.JSON, nullable=True)
    verification_status = db.Column(
        db.Enum(
            "pending",
            "approved",
            "flagged",
            "auto_flagged",
            name="verification_status_enum",
        ),
        default="pending",
    )
    server_side_checks = db.Column(
        db.JSON, nullable=True
    )  # Server-side security validations

    # Version control for answers
    answer_version = db.Column(db.Integer, default=1, nullable=False)
    last_sync_time = db.Column(db.DateTime, nullable=True)
    client_timestamp = db.Column(db.DateTime, nullable=True)  # Client-reported time

    # Relationships
    answers = db.relationship(
        "Answer", backref="attempt", lazy="dynamic", cascade="all, delete-orphan"
    )

    # Add indexes for common queries
    __table_args__ = (
        db.Index("idx_exam_time", "exam_id", "started_at"),
        db.Index("idx_student_grading", "student_id", "is_graded"),
        db.Index("idx_verification", "verification_status"),
        db.Index("idx_security", "warning_count"),
        db.UniqueConstraint(
            "exam_id", "student_id", "answer_version", name="uq_attempt_version"
        ),
    )

    def calculate_score(self):
        """Calculate the total score for this attempt"""
        # Use a transaction to ensure consistent score calculation
        try:
            with db.session.begin_nested():
                total_points = (
                    db.session.query(db.func.sum(Question.points))
                    .filter(Question.exam_id == self.exam_id)
                    .scalar()
                    or 0
                )
                earned_points = 0
                # Get all answers in one query to avoid n+1 problem
                answers_with_points = (
                    db.session.query(
                        Answer.points_awarded,
                        Answer.is_correct,
                        Question.points,
                        Question.question_type,
                    )
                    .join(Question)
                    .filter(Answer.attempt_id == self.id)
                    .all()
                )

                for (
                    points_awarded,
                    is_correct,
                    max_points,
                    question_type,
                ) in answers_with_points:
                    if question_type == "mcq":
                        # For MCQ questions, use points_awarded if available, otherwise check is_correct
                        if points_awarded is not None:
                            earned_points += points_awarded
                        elif is_correct:
                            # If no points_awarded but is_correct is True, give full points
                            earned_points += max_points
                    else:
                        # For non-MCQ questions, use actual points awarded
                        if points_awarded is not None:
                            earned_points += points_awarded

                # Calculate percentage with proper decimal handling
                percentage = (
                    round((earned_points / total_points * 100), 2)
                    if total_points > 0
                    else 0
                )

                # Check if we need to apply auto-grading for MCQ questions
                if self.is_completed and not self.is_graded:
                    # Use no_autoflush to avoid premature flush and DB lock
                    with db.session.no_autoflush:
                        # Auto-grade MCQ questions that haven't been graded yet
                        mcq_answers = (
                            db.session.query(Answer)
                            .join(Question)
                            .filter(
                                Answer.attempt_id == self.id,
                                Question.question_type == "mcq",
                                Answer.is_correct.is_(
                                    None
                                ),  # Only grade ungraded answers
                            )
                            .all()
                        )

                        for answer in mcq_answers:
                            # For MCQ, check if selected option is correct
                            selected_option = answer.selected_option
                            if selected_option:
                                correct_option = (
                                    db.session.query(QuestionOption)
                                    .filter(
                                        QuestionOption.question_id
                                        == answer.question_id,
                                        QuestionOption.is_correct.is_(True),
                                    )
                                    .first()
                                )

                                answer.is_correct = (
                                    (selected_option.id == correct_option.id)
                                    if correct_option
                                    else False
                                )

                return {
                    "earned": earned_points,
                    "total": total_points,
                    "percentage": percentage,
                }
        except Exception as e:
            db.session.rollback()
            raise ValueError(f"Error calculating score: {str(e)}")

    @property
    def needs_grading(self):
        """Check if this attempt has any non-MCQ questions that need grading"""
        # Use efficient query to check for ungraded non-MCQ answers
        return (
            db.session.query(Answer.id)
            .join(Question)
            .filter(
                Answer.attempt_id == self.id,
                Question.question_type != "mcq",
                Answer.is_correct.is_(None),
            )
            .first()
            is not None
        )

    def validate_submission(self, submission_time, client_time=None):
        """
        Validate a submission attempt with comprehensive checks
        Returns (is_valid, message)
        """
        if self.is_completed:
            return False, "Attempt already completed"

        now = datetime.utcnow()

        # Check exam availability window
        if self.exam.available_until and now > self.exam.available_until:
            # Allow submission even after window expiry, but log it
            pass

        # Validate time limit
        time_limit = self.started_at + timedelta(minutes=self.exam.time_limit_minutes)
        grace_period = timedelta(minutes=2)  # 2 minute grace period

        # Allow submission even if expired, but track it
        if submission_time > (time_limit + grace_period):
            print(
                f"Submission time exceeded by {submission_time - (time_limit + grace_period)}"
            )
            # Set completed_at and is_completed when submitting after time limit
            self.completed_at = submission_time
            self.is_completed = True
            # Return True to allow submission but log it
            return True, "Time limit exceeded but allowing submission"

        # Check for suspicious time differences
        if client_time:
            time_diff = abs((client_time - now).total_seconds())
            if time_diff > 300:  # 5 minutes
                return False, "Client time significantly differs from server time"

        # Validate security requirements
        if self.exam.require_lockdown and not self.secure_browser_active:
            return False, "Secure browser requirement not met"

        if self.exam.require_webcam and not self.webcam_active:
            return False, "Webcam requirement not met"

        max_warnings = getattr(
            self.exam, "max_warnings", 3
        )  # Default to 3 if not defined
        if self.warning_count > max_warnings:
            return False, "Maximum warning count exceeded"

        return True, "Submission validated"

    def log_event(self, event_type, data, severity="info"):
        """Log a security or browser event with proper validation"""
        if len(str(data)) > 10000:  # Limit event data size
            data = {"error": "Event data too large", "truncated": True}

        timestamp = datetime.utcnow()
        event = {
            "type": event_type,
            "timestamp": timestamp.isoformat(),
            "data": data,
            "severity": severity,
        }

        if event_type.startswith("security_"):
            self.security_events = self.security_events or []
            self.security_events.append(event)
        elif event_type.startswith("browser_"):
            self.browser_events = self.browser_events or []
            self.browser_events.append(event)
        elif event_type.startswith("warning_"):
            self.warning_events = self.warning_events or []
            self.warning_events.append(event)
            self.warning_count += 1

        # Auto-flag if too many events
        max_warnings = getattr(
            self.exam, "max_warnings", 3
        )  # Default to 3 if not defined
        if self.warning_count >= max_warnings:
            self.verification_status = "auto_flagged"


class Answer(db.Model):
    __tablename__ = "answers"

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(
        db.Integer, db.ForeignKey("exam_attempts.id"), nullable=False
    )
    question_id = db.Column(db.Integer, db.ForeignKey("questions.id"), nullable=False)
    selected_option_id = db.Column(
        db.Integer, db.ForeignKey("question_options.id"), nullable=True
    )
    text_answer = db.Column(db.Text, nullable=True)
    code_answer = db.Column(db.Text, nullable=True)  # New field for code answers
    is_correct = db.Column(
        db.Boolean, nullable=True
    )  # For MCQs/text/code: null=needs grading, true=correct, false=incorrect
    points_awarded = db.Column(
        db.DECIMAL(5, 2), nullable=True
    )  # Store exact points awarded for partial credit
    teacher_feedback = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationship to the selected option (if MCQ)
    selected_option = db.relationship("QuestionOption")


class ExamReview(db.Model):
    __tablename__ = "exam_reviews"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1-5 stars
    feedback = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    # Both relationships are managed by their respective parent classes
    # student relationship is managed by the User class


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    type = db.Column(
        db.String(50), nullable=False
    )  # 'info', 'exam_graded', 'exam_created', etc.
    related_id = db.Column(
        db.Integer, nullable=True
    )  # Optional ID of related entity (exam, attempt)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationship is managed by User class


class SecurityLog(db.Model):
    """
    Table for tracking security-related events in the system
    Used for auditing, forensics, and detecting potential threats
    """

    __tablename__ = "security_logs"

    id = db.Column(db.Integer, primary_key=True)
    event_type = db.Column(
        db.String(50), nullable=False
    )  # LOGIN_FAIL, ACCESS_VIOLATION, etc.
    description = db.Column(db.String(255), nullable=False)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=True
    )  # May be anonymous
    ip_address = db.Column(db.String(50), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    path = db.Column(db.String(255), nullable=True)
    method = db.Column(db.String(10), nullable=True)  # HTTP method
    severity = db.Column(
        db.String(10), nullable=False, default="medium"
    )  # low, medium, high
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationship is already defined in the User model

    def __repr__(self):
        return f"<SecurityLog {self.id}: {self.event_type}>"


class Group(db.Model):
    """Model for managing class/course groups (Google Classroom style)"""

    __tablename__ = "groups"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    subject = db.Column(db.String(50))  # Subject area
    section = db.Column(db.String(20))  # Class section/period
    room = db.Column(db.String(20))  # Physical or virtual room
    code = db.Column(
        db.String(6), unique=True, nullable=False
    )  # Joining code for students
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    archived = db.Column(db.Boolean, default=False)  # For archiving old classes

    # Relationships with proper overlaps
    students = db.relationship(
        "User",
        secondary="group_membership",
        back_populates="joined_groups",
        lazy="dynamic",
        overlaps="joined_groups",
    )
    teacher = db.relationship(
        "User",
        back_populates="owned_groups",
        foreign_keys=[teacher_id],
        overlaps="owned_classes",
    )
    exams = db.relationship(
        "Exam",
        back_populates="group",
        lazy="dynamic",
        foreign_keys="Exam.group_id",
        overlaps="class_group",
    )

    def generate_code(self):
        """Generate a unique joining code"""
        import random
        import string

        while True:
            code = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
            if not Group.query.filter_by(code=code).first():
                return code

    def get_active_exams(self):
        """Get all published exams for this class that are currently active"""
        now = datetime.utcnow()
        return self.exams.filter(
            Exam.is_published.is_(True),
            (Exam.available_from <= now) | (Exam.available_from.is_(None)),
            (Exam.available_until >= now) | (Exam.available_until.is_(None)),
        ).all()

    def get_upcoming_exams(self):
        """Get all published exams that aren't active yet"""
        now = datetime.utcnow()
        return self.exams.filter(
            Exam.is_published.is_(True), Exam.available_from > now
        ).all()

    def get_past_exams(self):
        """Get all completed exams"""
        now = datetime.utcnow()
        return self.exams.filter(
            Exam.is_published.is_(True), Exam.available_until < now
        ).all()


class GroupMembership(db.Model):
    """Model for managing group memberships"""

    __tablename__ = "group_membership"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey("groups.id"), nullable=False)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Add unique constraint to prevent duplicate memberships
    __table_args__ = (db.UniqueConstraint("user_id", "group_id"),)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class ActivityLog(db.Model):
    """Model for tracking all user activities"""

    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    action = db.Column(db.String(100), nullable=False)
    category = db.Column(
        db.String(50), nullable=False
    )  # e.g., 'exam', 'question', 'auth', etc.
    details = db.Column(db.JSON, nullable=True)  # Store additional context as JSON
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    user = db.relationship("User", backref=db.backref("activity_logs", lazy=True))

    @classmethod
    def log_activity(
        cls, user_id, action, category, details=None, ip_address=None, user_agent=None
    ):
        """Create and save a new activity log entry"""
        log = cls(
            user_id=user_id,
            action=action,
            category=category,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.session.add(log)
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"Error logging activity: {str(e)}")
