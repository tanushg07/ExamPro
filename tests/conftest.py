"""Shared pytest fixtures.

The suite runs against ``TEST_DATABASE_URL`` when set (e.g. MySQL in CI) and
otherwise against a throwaway SQLite file, so it never touches development data.
"""

import os
import tempfile

import pytest

from app import create_app
from app.models import Exam, Question, User, db
from config import Config


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    ENABLE_SCHEDULER = False
    SESSION_COOKIE_SECURE = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL") or (
        "sqlite:///" + os.path.join(tempfile.gettempdir(), "exampro_pytest.db")
    )


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def runner(app):
    return app.test_cli_runner()


def _make_user(username, user_type):
    user = User(username=username, email=f"{username}@example.com", user_type=user_type)
    user.set_password("password")
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def admin_user(app):
    return _make_user("admin", "admin")


@pytest.fixture
def teacher_user(app):
    return _make_user("teacher", "teacher")


@pytest.fixture
def student_user(app):
    return _make_user("student", "student")


@pytest.fixture
def auth_client(client, teacher_user):
    client.post(
        "/login",
        data={"username": "teacher", "password": "password"},
        follow_redirects=True,
    )
    return client


@pytest.fixture
def sample_exam(app, teacher_user):
    exam = Exam(
        title="Test Exam",
        description="This is a test exam",
        time_limit_minutes=60,
        creator_id=teacher_user.id,
        is_published=True,
    )
    db.session.add(exam)
    db.session.flush()
    db.session.add(
        Question(
            exam_id=exam.id,
            question_text="What is 2+2?",
            question_type="mcq",
            points=1,
            order=1,
        )
    )
    db.session.commit()
    return exam
