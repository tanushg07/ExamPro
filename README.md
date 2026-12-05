# ExamPro

An online examination platform built with Flask. It supports role-based workflows for
administrators, teachers, and students: exam authoring, timed attempts, grading, analytics,
notifications, and anti-cheat event tracking.

## Features

- **Role-based access** for admins, teachers, and students.
- **Exam authoring:** multiple-choice and text/code questions, publish/unpublish, availability
  windows, optional randomisation and one-question-at-a-time delivery.
- **Grading:** automatic MCQ scoring, manual grading queue, gradebook, and CSV export.
- **Groups:** teachers create groups, students join, and exams are assigned to groups.
- **Reviews:** students rate and review exams; teachers view reviews and averages.
- **Notifications:** deadline reminders and exam/grade notifications, with optional email.
- **Integrity signals:** attempts record IP, user agent, warning counts and security events.
- **Operations:** health check endpoint, Docker image, gunicorn production server, CI pipeline.

## Quick start

Requires **Python 3.12** (3.11 also works).

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                 # then edit SECRET_KEY at minimum
python app.py                        # http://127.0.0.1:5000
```

On first start the application creates any missing tables in the configured database.

## Configuration

All configuration comes from environment variables (see `.env.example`).

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | `production` refuses to start without `SECRET_KEY`. |
| `SECRET_KEY` | *required in production* | Session signing key. |
| `DATABASE_URL` | `sqlite:///exampro_dev.db` | SQLAlchemy URL (SQLite, MySQL, or PostgreSQL). |
| `SESSION_COOKIE_SECURE` | `true` | Set `false` only for local plain-HTTP testing. |
| `ENABLE_SCHEDULER` | `true` | Runs deadline notifications inside the web process. |
| `MAIL_*` | unset | SMTP settings for email notifications. |
| `HOST`, `PORT`, `FLASK_DEBUG` | `127.0.0.1`, `5000`, `0` | Development server options. |

Generate a secret key with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

## Running in production

```bash
APP_ENV=production SECRET_KEY=... DATABASE_URL=... gunicorn --bind 0.0.0.0:5000 wsgi:app
```

Keep `ENABLE_SCHEDULER` to a single process. With several gunicorn workers, set
`ENABLE_SCHEDULER=false` and run the scheduler separately (see below), otherwise every worker
sends its own notifications.

### Scheduled jobs

Deadline notifications can run as a standalone job from cron or Task Scheduler:

```bash
python -m scripts.scheduler        # run from the project root
```

## Docker

```bash
docker compose up --build                       # local dev: SQLite in ./instance
docker compose -f docker-compose.prod.yml up -d # production-style: PostgreSQL + web + scheduler
```

The production compose file requires `POSTGRES_PASSWORD` and `SECRET_KEY` in the environment or
a `.env` file; it refuses to start without them.

The image runs as a non-root user, serves through gunicorn, and exposes a health check at
`/healthz` that verifies database connectivity.

## Project layout

```text
ExamPro/
├── app.py                      # Development entrypoint
├── wsgi.py                     # Production entrypoint (gunicorn wsgi:app)
├── config.py                   # Environment-driven configuration
├── app/
│   ├── __init__.py             # Application factory, extensions, blueprints, error pages
│   ├── models.py               # SQLAlchemy models
│   ├── auth.py                 # Login, logout, profile
│   ├── routes.py               # Main, teacher, and student routes
│   ├── admin_routes.py         # Admin routes
│   ├── group_routes.py         # Group management
│   ├── forms.py                # WTForms definitions
│   ├── security.py             # Rate limiting, input sanitisation, security logging
│   ├── exam_security.py        # Attempt integrity checks
│   ├── notifications.py        # Notification creation
│   ├── email.py                # Email delivery
│   ├── background_tasks.py     # In-process scheduler
│   ├── decorators.py           # Role-based access decorators
│   ├── filters.py              # Jinja template filters
│   └── enums.py                # Shared enumerations
├── scripts/
│   ├── create_db.py            # Create tables from models
│   └── scheduler.py            # Run deadline notifications once
├── migrations/                 # Alembic revisions (see docs/known-issues.md)
├── database/legacy/            # Historical SQL schema dumps (reference only)
├── examples/demo_questions.csv # Sample file for the question importer
├── templates/                  # Jinja2 templates
├── static/                     # CSS and JavaScript
├── tests/                      # pytest suite
├── docs/                       # Design notes and known issues
└── .github/workflows/          # CI and CD pipelines
```

## Development workflow

```bash
make install-dev    # install runtime + dev dependencies
make run            # development server with debug on
make test           # run the test suite
make lint           # flake8 + black --check
make format         # auto-format with black
make check          # lint + test (what CI runs)
make coverage       # tests with a coverage report
```

Install the pre-commit hooks once so formatting and linting run before each commit:

```bash
pre-commit install
```

### Testing

The test suite uses a throwaway database. By default it creates a SQLite file in the system
temp directory. To run against another database, set `TEST_DATABASE_URL`:

```bash
TEST_DATABASE_URL=mysql+mysqlconnector://user:pass@127.0.0.1/exam_platform_test make test
```

## Continuous integration

`.github/workflows/ci.yml` runs on every pull request and on pushes to `main`:

1. Installs dependencies on Python 3.12.
2. Runs flake8 and black in check mode.
3. Runs the test suite with coverage against a MySQL 8 service container.
4. Builds the Docker image and starts it, then checks `/healthz`.

The `cd.yml` workflow publishes the image to GitHub Container Registry after CI passes on `main`.

## Troubleshooting

- **`SECRET_KEY must be set when APP_ENV=production`**: export `SECRET_KEY` or set `APP_ENV=development`.
- **Login does not persist over `http://`**: set `SESSION_COOKIE_SECURE=false` for local plain-HTTP.
- **Container reported unhealthy**: check `docker compose logs web`; the health check fails
  when the database is unreachable.
- **Tests fail with stale data**: delete the temp file `exampro_pytest.db` in your system temp
  directory and re-run.

## Known limitations

See [docs/known-issues.md](docs/known-issues.md) for the full list, including the migration
history that needs to be rebaselined before schema changes can be applied with Alembic.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

No license has been declared for this project yet. Add a `LICENSE` file before distributing.
