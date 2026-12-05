# Changelog

## Unreleased

### Fixed
- `/healthz` was defined inside another function after a `return`, so it was never registered.
  Docker health checks always failed. It is now registered and verifies database connectivity.
- Background scheduler used a raw SQL string, which SQLAlchemy 2.x rejects. Now uses `text()`.
- `SECRET_KEY` silently fell back to a per-process random value even in production, which
  invalidates sessions across restarts and workers. Production now refuses to start without it.
- Bare `except:` clauses (which also catch `KeyboardInterrupt`/`SystemExit`) changed to
  `except Exception:`.
- Redundant or shadowing imports removed, including a module-level import placed mid-file.
- Debug server flags (`debug=True`, `0.0.0.0`) are now controlled by environment variables.

### Changed
- Application factory simplified: one place registers filters, context processors, blueprints
  and error handlers. Duplicate registrations removed.
- `Model.column == True/False/None` in SQL filters changed to `.is_(...)` (same SQL semantics,
  idiomatic SQLAlchemy).
- Production container runs as a non-root user under gunicorn.
- Production compose runs the scheduler as a single separate service.
- Requirements split into `requirements.txt` (runtime) and `requirements-dev.txt` (tooling).
  Unused packages removed (`requests`, `flask-moment`, `pytest-flask`); `gunicorn` added.
- CI uses Python 3.12, enforces flake8 and black on the full codebase, reports coverage, and
  verifies the container health endpoint.

### Removed
- Committed secrets (`.env`) and IDE/virtualenv folders.
- Dead duplicate modules (`*_fixed`, `*_backup`, `*_clean`, unreachable `services/`) that were not
  imported by the running application.
- Unused templates and one-off patch scripts. Originals are preserved in the source archive.
- Hardcoded database credentials from CI and test configuration.

### Known issues
See `docs/known-issues.md`.
