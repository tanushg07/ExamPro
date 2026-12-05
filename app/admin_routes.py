from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    abort,
    current_app,
)
from flask_login import login_required, current_user
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload
from .decorators import admin_required
from .security import log_and_sanitize_error, sanitize_database_error
from .models import (
    db,
    User,
    Exam,
    ExamAttempt,
    Question,
    QuestionOption,
    Answer,
    ExamReview,
    ActivityLog,
    Group,
)
from .forms import UserEditForm, CreateUserForm, ExamForm, QuestionForm
from werkzeug.security import generate_password_hash

# Create blueprint
admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    form = UserEditForm(current_user=current_user, target_user=user, obj=user)

    if form.validate_on_submit():
        # Security checks for privilege escalation prevention
        original_user_type = user.user_type
        new_user_type = form.user_type.data

        # Prevent non-super-admins from modifying admin users
        if user.user_type == "admin" and not current_user.is_super_admin():
            flash(
                "Access denied: Only super administrators can modify admin accounts.",
                "danger",
            )
            return redirect(url_for("main.admin_dashboard"))

        # Prevent privilege escalation to admin
        if new_user_type == "admin" and not current_user.is_super_admin():
            flash(
                "Access denied: Only super administrators can create or promote users to admin.",
                "danger",
            )
            return redirect(url_for("main.admin_dashboard"))

        # Prevent self-demotion for admins
        if (
            user.id == current_user.id
            and original_user_type == "admin"
            and new_user_type != "admin"
        ):
            flash("Cannot demote your own admin account.", "danger")
            return redirect(url_for("main.admin_dashboard"))

        try:
            user.username = form.username.data
            user.email = form.email.data

            # Only allow user type change if authorized
            if current_user.is_super_admin() or (
                original_user_type != "admin" and new_user_type != "admin"
            ):
                user.user_type = new_user_type

            db.session.commit()

            # Log privilege changes for security monitoring
            if original_user_type != new_user_type:
                ActivityLog.log_activity(
                    user_id=current_user.id,
                    action="privilege_change",
                    category="security",
                    details={
                        "target_user_id": user.id,
                        "target_username": user.username,
                        "old_type": original_user_type,
                        "new_type": new_user_type,
                    },
                    ip_address=request.remote_addr,
                    user_agent=str(request.user_agent),
                )

            flash("User updated successfully!", "success")
            return redirect(url_for("main.admin_dashboard"))
        except SQLAlchemyError as e:
            db.session.rollback()
            current_app.logger.error(f"Error updating user {user_id}: {str(e)}")
            flash(sanitize_database_error(e), "danger")
        except Exception as e:
            db.session.rollback()
            flash(
                log_and_sanitize_error(
                    e, "updating user", current_user.id, f"user_id: {user_id}"
                ),
                "danger",
            )

    return render_template("admin/edit_user.html", form=form, user=user)


@admin_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)

    # Enhanced security checks
    if user.user_type == "admin" and not current_user.is_super_admin():
        flash(
            "Access denied: Only super administrators can delete admin accounts.",
            "danger",
        )
        return redirect(url_for("main.admin_dashboard"))

    if user.is_super_admin():
        flash("Cannot delete super administrator accounts.", "danger")
        return redirect(url_for("main.admin_dashboard"))

    if user.id == current_user.id:
        flash("Cannot delete your own account.", "danger")
        return redirect(url_for("main.admin_dashboard"))

    try:
        from .models import (
            Notification,
            SecurityLog,
            GroupMembership,
            ActivityLog,
            Answer,
            ExamReview,
            Question,
            QuestionOption,
        )

        # Delete all related records in the correct order to handle foreign key constraints

        # 1. Delete answers for all exam attempts by this user
        for attempt in ExamAttempt.query.filter_by(student_id=user.id).all():
            Answer.query.filter_by(attempt_id=attempt.id).delete()

        # 2. Delete exam attempts by this user
        ExamAttempt.query.filter_by(student_id=user.id).delete()

        # 3. Delete exam reviews by this user
        ExamReview.query.filter_by(student_id=user.id).delete()

        # 4. Delete all exams created by this user (and their related data)
        for exam in Exam.query.filter_by(creator_id=user.id).all():
            # Delete answers for all attempts on this exam
            for attempt in ExamAttempt.query.filter_by(exam_id=exam.id).all():
                Answer.query.filter_by(attempt_id=attempt.id).delete()

            # Delete all attempts on this exam
            ExamAttempt.query.filter_by(exam_id=exam.id).delete()

            # Delete all reviews for this exam
            ExamReview.query.filter_by(exam_id=exam.id).delete()

            # Delete question options and questions for this exam
            for question in Question.query.filter_by(exam_id=exam.id).all():
                QuestionOption.query.filter_by(question_id=question.id).delete()
            Question.query.filter_by(exam_id=exam.id).delete()

        # 5. Delete exams created by this user
        Exam.query.filter_by(creator_id=user.id).delete()

        # 6. Handle groups owned by this user (if teacher)
        if user.user_type == "teacher":
            # For groups owned by this teacher, we need to delete them completely
            # since teacher_id cannot be null and we're deleting the teacher
            owned_groups = Group.query.filter_by(teacher_id=user.id).all()
            for group in owned_groups:
                # First remove all group memberships
                GroupMembership.query.filter_by(group_id=group.id).delete()

                # Delete all exams in this group (and their related data)
                group_exams = Exam.query.filter_by(group_id=group.id).all()
                for exam in group_exams:
                    # Delete answers for all attempts on this exam
                    for attempt in ExamAttempt.query.filter_by(exam_id=exam.id).all():
                        Answer.query.filter_by(attempt_id=attempt.id).delete()

                    # Delete all attempts on this exam
                    ExamAttempt.query.filter_by(exam_id=exam.id).delete()

                    # Delete all reviews for this exam
                    ExamReview.query.filter_by(exam_id=exam.id).delete()

                    # Delete question options and questions for this exam
                    for question in Question.query.filter_by(exam_id=exam.id).all():
                        QuestionOption.query.filter_by(question_id=question.id).delete()
                    Question.query.filter_by(exam_id=exam.id).delete()

                # Delete the exams
                Exam.query.filter_by(group_id=group.id).delete()

                # Finally delete the group
                db.session.delete(group)
                current_app.logger.info(
                    f"Deleted group {group.id} ({group.name}) due to teacher deletion"
                )

        # 7. Delete group memberships (student enrollments)
        GroupMembership.query.filter_by(user_id=user.id).delete()

        # 8. Delete notifications for this user
        Notification.query.filter_by(user_id=user.id).delete()

        # 9. Delete security logs for this user
        SecurityLog.query.filter_by(user_id=user.id).delete()

        # 10. Delete activity logs for this user
        ActivityLog.query.filter_by(user_id=user.id).delete()

        # 11. Finally, delete the user
        db.session.delete(user)
        db.session.commit()
        flash("User deleted successfully!", "success")

    except SQLAlchemyError as e:
        db.session.rollback()
        current_app.logger.error(f"Error deleting user {user_id}: {str(e)}")
        flash(sanitize_database_error(e), "danger")
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Unexpected error deleting user {user_id}: {str(e)}")
        flash(
            log_and_sanitize_error(
                e, "deleting user", current_user.id, f"user_id: {user_id}"
            ),
            "danger",
        )

    return redirect(url_for("main.admin_dashboard"))


@admin_bp.route("/exams/<int:exam_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete_exam(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    try:
        exam_details = {
            "exam_id": exam.id,
            "title": exam.title,
            "creator_id": exam.creator_id,
            "is_published": exam.is_published,
            "group_id": exam.group_id,
        }

        # Delete in correct order to handle foreign key constraints
        # 1. Delete answers from exam attempts
        for attempt in ExamAttempt.query.filter_by(exam_id=exam.id).all():
            db.session.query(Answer).filter_by(attempt_id=attempt.id).delete()

        # 2. Delete exam attempts
        attempts_count = ExamAttempt.query.filter_by(exam_id=exam.id).delete()

        # 3. Delete exam reviews
        reviews_count = db.session.query(ExamReview).filter_by(exam_id=exam.id).delete()

        # 4. Delete question options and questions
        questions_count = 0
        for question in Question.query.filter_by(exam_id=exam.id).all():
            questions_count += 1
            db.session.query(QuestionOption).filter_by(question_id=question.id).delete()
        Question.query.filter_by(exam_id=exam.id).delete()

        # 5. Finally delete the exam
        db.session.delete(exam)
        db.session.commit()

        # Log exam deletion
        ActivityLog.log_activity(
            user_id=current_user.id,
            action="delete_exam",
            category="exam",
            details={
                **exam_details,
                "deleted_items": {
                    "attempts": attempts_count,
                    "reviews": reviews_count,
                    "questions": questions_count,
                },
            },
            ip_address=request.remote_addr,
            user_agent=str(request.user_agent),
        )

        flash("Exam deleted successfully!", "success")
    except SQLAlchemyError as e:
        db.session.rollback()
        current_app.logger.error(f"Error deleting exam {exam_id}: {str(e)}")
        flash(sanitize_database_error(e), "danger")
    except Exception as e:
        db.session.rollback()
        flash(
            log_and_sanitize_error(
                e, "deleting exam", current_user.id, f"exam_id: {exam_id}"
            ),
            "danger",
        )

    return redirect(url_for("main.admin_dashboard"))


@admin_bp.route("/exams/<int:exam_id>/toggle-publish", methods=["POST"])
@login_required
@admin_required
def toggle_exam_publish(exam_id):
    exam = Exam.query.get_or_404(exam_id)

    try:
        exam.is_published = not exam.is_published
        db.session.commit()
        status = "published" if exam.is_published else "unpublished"
        flash(f"Exam {status} successfully!", "success")
    except SQLAlchemyError as e:
        db.session.rollback()
        current_app.logger.error(
            f"Error updating exam status for exam {exam_id}: {str(e)}"
        )
        flash(sanitize_database_error(e), "danger")
    except Exception as e:
        db.session.rollback()
        flash(
            log_and_sanitize_error(
                e, "updating exam status", current_user.id, f"exam_id: {exam_id}"
            ),
            "danger",
        )

    return redirect(url_for("main.admin_dashboard"))


@admin_bp.route("/users/create", methods=["GET", "POST"])
@login_required
@admin_required
def create_user():
    form = CreateUserForm(current_user=current_user)
    if form.validate_on_submit():
        try:
            # Security check for admin creation
            if form.user_type.data == "admin" and not current_user.is_super_admin():
                flash(
                    "Access denied: Only super administrators can create admin accounts.",
                    "danger",
                )
                return render_template("admin/create_user.html", form=form)

            # Check if username or email already exists
            if User.query.filter_by(username=form.username.data).first():
                flash("Username already exists.", "danger")
                return render_template("admin/create_user.html", form=form)

            if User.query.filter_by(email=form.email.data).first():
                flash("Email already exists.", "danger")
                return render_template("admin/create_user.html", form=form)

            user = User(
                username=form.username.data,
                email=form.email.data,
                user_type=form.user_type.data,
                password_hash=generate_password_hash(form.password.data),
            )
            db.session.add(user)
            db.session.commit()

            # Log user creation for security monitoring
            ActivityLog.log_activity(
                user_id=current_user.id,
                action="user_creation",
                category="security",
                details={
                    "created_user_id": user.id,
                    "created_username": user.username,
                    "created_user_type": user.user_type,
                },
                ip_address=request.remote_addr,
                user_agent=str(request.user_agent),
            )

            flash("User created successfully!", "success")
            return redirect(url_for("main.admin_dashboard"))
        except SQLAlchemyError as e:
            db.session.rollback()
            current_app.logger.error(f"Error creating user: {str(e)}")
            flash(sanitize_database_error(e), "danger")
        except Exception as e:
            db.session.rollback()
            flash(log_and_sanitize_error(e, "creating user", current_user.id), "danger")

    return render_template("admin/create_user.html", form=form)


@admin_bp.route("/exams/create", methods=["GET", "POST"])
@login_required
@admin_required
def create_exam():
    form = ExamForm()

    # Populate class choices for the form - admins can assign to any group
    groups = Group.query.all()
    form.group_id.choices = [(g.id, g.name) for g in groups]

    if form.validate_on_submit():
        try:
            exam = Exam(
                title=form.title.data,
                description=form.description.data,
                time_limit_minutes=form.time_limit_minutes.data,
                creator_id=current_user.id,
                is_published=form.is_published.data,
                group_id=form.group_id.data,
            )
            db.session.add(exam)
            db.session.commit()

            # Log exam creation
            ActivityLog.log_activity(
                user_id=current_user.id,
                action="create_exam",
                category="exam",
                details={
                    "exam_id": exam.id,
                    "title": exam.title,
                    "time_limit": exam.time_limit_minutes,
                    "group_id": exam.group_id,
                    "is_published": exam.is_published,
                },
                ip_address=request.remote_addr,
                user_agent=str(request.user_agent),
            )

            flash("Exam created successfully!", "success")
            return redirect(url_for("admin.edit_exam", exam_id=exam.id))
        except SQLAlchemyError as e:
            db.session.rollback()
            current_app.logger.error(f"Error creating exam: {str(e)}")
            flash(sanitize_database_error(e), "danger")
        except Exception as e:
            db.session.rollback()
            flash(log_and_sanitize_error(e, "creating exam", current_user.id), "danger")

    return render_template("admin/create_exam.html", form=form)


@admin_bp.route("/settings", methods=["GET", "POST"])
@login_required
@admin_required
def system_settings():
    if request.method == "POST":
        try:
            # Update system settings
            current_app.config["MAIL_SERVER"] = request.form.get("mail_server")
            current_app.config["MAIL_PORT"] = int(request.form.get("mail_port"))
            # Add more settings as needed

            flash("Settings updated successfully!", "success")
        except Exception as e:
            current_app.logger.error(f"Error updating settings: {str(e)}")
            flash(
                log_and_sanitize_error(e, "updating settings", current_user.id),
                "danger",
            )

    return render_template("admin/settings.html")


@admin_bp.route("/send-mass-notification", methods=["POST"])
@login_required
@admin_required
def send_mass_notification():
    try:
        recipient_group = request.form.get("recipient_group")
        subject = request.form.get("subject")
        content = request.form.get("content")

        if not subject or not content:
            flash("Subject and content are required.", "danger")
            return redirect(url_for("main.admin_dashboard"))

        # Get recipients based on selected group
        if recipient_group == "all":
            recipients = User.query.filter(User.id != current_user.id).all()
        elif recipient_group == "teachers":
            recipients = (
                User.query.filter_by(user_type="teacher")
                .filter(User.id != current_user.id)
                .all()
            )
        elif recipient_group == "students":
            recipients = User.query.filter_by(user_type="student").all()
        else:
            flash("Invalid recipient group selected.", "danger")
            return redirect(url_for("main.admin_dashboard"))

        # Format the message with the subject
        message = f"{subject}\n\n{content}"

        sent_count = 0
        for recipient in recipients:
            try:
                from .notifications import send_notification

                # Send notification
                send_notification(
                    user_id=recipient.id,
                    message=message,
                    notification_type="admin_message",
                    related_id=None,
                )
                sent_count += 1
            except Exception as e:
                current_app.logger.error(
                    f"Error sending notification to user {recipient.id}: {str(e)}"
                )
                continue

        if sent_count > 0:
            flash(
                f"Notification sent successfully to {sent_count} recipients!", "success"
            )
        else:
            flash("No notifications were sent. Please try again.", "warning")

    except Exception as e:
        current_app.logger.error(f"Request error: {str(e)}")
        flash(
            log_and_sanitize_error(e, "sending mass notification", current_user.id),
            "danger",
        )

    return redirect(url_for("main.admin_dashboard"))


@admin_bp.route("/activities", methods=["GET"])
@login_required
@admin_required
def view_all_activities():
    """View all recent activities in the system"""
    page = request.args.get("page", 1, type=int)
    per_page = 25  # Show 25 activities per page

    # Get all exam attempts with related data, ordered by most recent
    activities_query = ExamAttempt.query.options(
        joinedload(ExamAttempt.student), joinedload(ExamAttempt.exam)
    ).order_by(ExamAttempt.started_at.desc())

    # Paginate the results
    activities = activities_query.paginate(
        page=page, per_page=per_page, error_out=False
    )

    return render_template("admin/all_activities.html", activities=activities)


@admin_bp.route("/exams/<int:exam_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def edit_exam(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    questions = Question.query.filter_by(exam_id=exam_id).order_by(Question.order).all()

    form = ExamForm(obj=exam)
    # Populate group choices - admins can assign to any group
    groups = Group.query.all()
    form.group_id.choices = [(g.id, g.name) for g in groups]

    question_form = QuestionForm()

    if request.method == "POST":
        if "update_settings" in request.form:
            if form.validate_on_submit():
                try:
                    exam.title = form.title.data
                    exam.description = form.description.data
                    exam.time_limit_minutes = form.time_limit_minutes.data
                    exam.group_id = form.group_id.data
                    exam.is_published = form.is_published.data

                    db.session.commit()

                    # Log exam update for security monitoring
                    ActivityLog.log_activity(
                        user_id=current_user.id,
                        action="update_exam",
                        category="exam",
                        details={
                            "exam_id": exam.id,
                            "title": exam.title,
                            "is_published": exam.is_published,
                        },
                        ip_address=request.remote_addr,
                        user_agent=str(request.user_agent),
                    )

                    flash("Exam updated successfully!", "success")
                    return redirect(url_for("admin.edit_exam", exam_id=exam_id))
                except SQLAlchemyError as e:
                    db.session.rollback()
                    current_app.logger.error(f"Error updating exam {exam_id}: {str(e)}")
                    flash(sanitize_database_error(e), "danger")
                except Exception as e:
                    db.session.rollback()
                    flash(
                        log_and_sanitize_error(
                            e, "updating exam", current_user.id, f"exam_id: {exam_id}"
                        ),
                        "danger",
                    )

        elif "add_question" in request.form:
            if question_form.validate_on_submit():
                try:
                    question = Question(
                        exam_id=exam_id,
                        question_text=question_form.question_text.data,
                        question_type=question_form.question_type.data,
                        points=question_form.points.data,
                        order=len(questions) + 1,
                    )
                    db.session.add(question)

                    if question.question_type == "mcq":
                        option_count = 0
                        for option_form in question_form.options:
                            if option_form.option_text.data:
                                option = QuestionOption(
                                    question=question,
                                    option_text=option_form.option_text.data,
                                    is_correct=option_form.is_correct.data,
                                )
                                db.session.add(option)
                                option_count += 1

                    db.session.commit()

                    # Log question addition
                    ActivityLog.log_activity(
                        user_id=current_user.id,
                        action="add_question",
                        category="exam",
                        details={
                            "exam_id": exam.id,
                            "question_type": question.question_type,
                            "points": question.points,
                        },
                        ip_address=request.remote_addr,
                        user_agent=str(request.user_agent),
                    )

                    flash("Question added successfully!", "success")
                    return redirect(url_for("admin.edit_exam", exam_id=exam_id))
                except SQLAlchemyError as e:
                    db.session.rollback()
                    current_app.logger.error(
                        f"Error adding question to exam {exam_id}: {str(e)}"
                    )
                    flash(sanitize_database_error(e), "danger")
                except Exception as e:
                    db.session.rollback()
                    flash(
                        log_and_sanitize_error(
                            e, "adding question", current_user.id, f"exam_id: {exam_id}"
                        ),
                        "danger",
                    )

    return render_template(
        "admin/edit_exam.html",
        form=form,
        exam=exam,
        questions=questions,
        question_form=question_form,
    )


@admin_bp.route(
    "/exams/<int:exam_id>/questions/<int:question_id>/delete", methods=["POST"]
)
@login_required
@admin_required
def delete_question(exam_id, question_id):
    """Admin route to delete a question from an exam"""
    Exam.query.get_or_404(exam_id)  # 404 if the exam does not exist
    question = Question.query.get_or_404(question_id)

    # Verify question belongs to the exam
    if question.exam_id != exam_id:
        abort(403)

    try:
        db.session.delete(question)
        db.session.commit()

        # Log question deletion for security monitoring
        ActivityLog.log_activity(
            user_id=current_user.id,
            action="delete_question",
            category="exam",
            details={
                "exam_id": exam_id,
                "question_id": question_id,
                "question_type": question.question_type,
            },
            ip_address=request.remote_addr,
            user_agent=str(request.user_agent),
        )

        flash("Question deleted successfully!", "success")
    except SQLAlchemyError as e:
        db.session.rollback()
        current_app.logger.error(f"Error deleting question {question_id}: {str(e)}")
        flash(sanitize_database_error(e), "danger")
    except Exception as e:
        db.session.rollback()
        flash(
            log_and_sanitize_error(
                e, "deleting question", current_user.id, f"question_id: {question_id}"
            ),
            "danger",
        )

    return redirect(url_for("admin.edit_exam", exam_id=exam_id))
