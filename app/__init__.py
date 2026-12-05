"""Application factory for ExamPro.

``create_app`` wires extensions, registers blueprints, and installs error
handlers. Module-level extension objects (``db``, ``login_manager``, ...) are
created here so that models and routes can import them without circularity.
"""

from __future__ import annotations

import os

from flask import Flask, g, render_template
from flask_login import LoginManager, current_user
from flask_mail import Mail
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect, generate_csrf
from sqlalchemy import text

from config import Config

db = SQLAlchemy()
mail = Mail()
csrf = CSRFProtect()
migrate = Migrate()

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "info"


@login_manager.user_loader
def load_user(user_id: str):
    from app.models import User

    return db.session.get(User, int(user_id))


def create_app(config_class=Config) -> Flask:
    """Build and configure the Flask application."""
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.from_object(config_class)

    # Ensure the instance folder exists (holds SQLite files and runtime data).
    os.makedirs(app.instance_path, exist_ok=True)

    _init_extensions(app)
    _register_template_filters(app)
    _register_context_processors(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_health_check(app)

    with app.app_context():
        _init_background_tasks(app)

    return app


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db)


def _register_template_filters(app: Flask) -> None:
    from app.filters import format_datetime, format_timedelta, timesince

    filters = {
        "format_datetime": format_datetime,
        # Templates use `datetime` and `timedelta` as filter names.
        "datetime": format_datetime,
        "timesince": timesince,
        "timedelta": format_timedelta,
    }
    app.jinja_env.filters.update(filters)


def _register_context_processors(app: Flask) -> None:
    @app.context_processor
    def inject_globals():
        from app.models import Notification

        return {
            "csrf_token": generate_csrf,
            "current_user": current_user,
            "Notification": Notification,
        }

    @app.after_request
    def add_csrf_header(response):
        if "csrf_token" not in g:
            g.csrf_token = generate_csrf()
        response.headers.set("X-CSRF-Token", g.csrf_token)
        return response


def _register_blueprints(app: Flask) -> None:
    from app.admin_routes import admin_bp
    from app.auth import auth_bp
    from app.group_routes import group_bp
    from app.routes import main_bp, student_bp, teacher_bp

    for blueprint in (auth_bp, main_bp, teacher_bp, student_bp, admin_bp, group_bp):
        app.register_blueprint(blueprint)


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found_error(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(429)
    def too_many_requests(error):
        return render_template("errors/429.html", minutes=5, seconds=0), 429

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500


def _register_health_check(app: Flask) -> None:
    """Liveness/readiness endpoint used by Docker and load balancers."""

    @app.route("/healthz")
    def healthz():
        try:
            db.session.execute(text("SELECT 1"))
        except Exception:  # pragma: no cover - exercised only when DB is down
            return {"status": "error", "database": "unreachable"}, 503
        return {"status": "ok", "database": "ok"}, 200


def _init_background_tasks(app: Flask) -> None:
    """Create tables and start the deadline-notification scheduler if enabled."""
    from app.background_tasks import register_task, start_scheduler
    from app.notifications import notify_exam_deadline_approaching

    db.create_all()

    register_task(notify_exam_deadline_approaching, 3600, "exam_deadline_notifications")
    if app.config.get("ENABLE_SCHEDULER") and not app.config.get("TESTING"):
        start_scheduler(app)
