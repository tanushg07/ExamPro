"""Development entrypoint: ``python app.py``.

For production use ``gunicorn wsgi:app`` (see the Dockerfile).
"""

import os

from dotenv import load_dotenv

load_dotenv()

from app import create_app, db  # noqa: E402
from app.models import (  # noqa: E402
    Answer,
    Exam,
    ExamAttempt,
    Question,
    QuestionOption,
    User,
)

app = create_app()


@app.shell_context_processor
def make_shell_context():
    return {
        "db": db,
        "User": User,
        "Exam": Exam,
        "Question": Question,
        "QuestionOption": QuestionOption,
        "ExamAttempt": ExamAttempt,
        "Answer": Answer,
    }


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )
