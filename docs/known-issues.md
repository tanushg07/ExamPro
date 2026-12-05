# Known issues and open decisions

These items were found during the cleanup but need an owner's decision or a larger change.
They are listed in priority order.

## Blocking

### 1. Migration history is branched and cannot be applied
`migrations/versions/` has **four heads**, so `flask db upgrade` refuses to run. Some files
also use filenames as revision IDs, and one earlier empty revision file was removed.
The app currently relies on `db.create_all()` at startup, which creates missing tables but does not
change existing columns.

**Decision needed:** confirm the schema of the live production database, then create a new
baseline migration from the models and `stamp` existing databases to it. Do not run `upgrade` on
production until this is done.

### 2. Secrets were committed to the repository
The original `.env` contained a database password and a `SECRET_KEY`. CI and test configuration
contained a MySQL root password. These values must be treated as compromised:

- Rotate the database password and `SECRET_KEY` (rotating `SECRET_KEY` invalidates existing sessions).
- If this code was ever pushed to a remote, rewrite history (`git filter-repo`) before making the
  repository public.

## High

### 3. MCQ `points_awarded` is never stored
In `app/routes.py` (submission handler), the assignment that sets `points_awarded` for MCQ answers
was joined onto a comment line, so it has not executed. Scoring still works because
`Exam` scoring in `app/models.py` falls back to `is_correct`. Restoring the line would also
freeze MCQ points at submission time, so a teacher editing question points later would no longer
change existing scores. Decide the intended behaviour, then either restore the assignment or delete
the comment.

### 4. Rate limiting is per process
`app/security.py` keeps login-attempt and request counters in module-level dictionaries. With more
than one gunicorn worker, each worker has its own counters, so limits are effectively multiplied.
Move these counters to a shared store (Redis or the database) before running multiple workers in
production.

### 5. Oversized route module
`app/routes.py` is about 2,700 lines and mixes teacher, student, grading, and analytics logic.
Split it into blueprint modules (`teacher/`, `student/`, `grading.py`, `analytics.py`) and move
query logic into services. Behaviour should be covered by tests before splitting.

## Medium

### 6. Mail settings change at runtime
`app/admin_routes.py` writes `MAIL_SERVER`/`MAIL_PORT` into `current_app.config` from a form. This
affects only the process that handled the request, and the change is lost on restart. Persist
these in the database or environment.

### 7. Debug and repair routes shipped to production
`/groups/debug-members/<id>` (`group.debug_members`) is a development page. It is limited to the
group's owning teacher, so it is not a leak, but it is still shipped to production. The
`/groups/fix-memberships/<id>` POST route modifies membership rows. Confirm it is still needed,
then remove it or restrict it to admins.

### 8. Logging uses print()
About 33 `print()` calls remain in `app/`. Replace with the `logging` module.

### 9. Dependency versions are old
Flask 2.2.5 and Werkzeug 2.2.3 are pinned for compatibility. They receive no security updates from
upstream. Plan an upgrade to Flask 3.x and SQLAlchemy 2.x with the test suite as a safety net.

## Verification gaps

- The MySQL code path (used by CI) has not been run locally in this cleanup. The suite passed on
  SQLite only.
- The Docker image was not built in the cleanup environment (no Docker daemon). The same gunicorn
  command and health check were verified directly.

## Other

- No `LICENSE` file. Choose a license before distributing.
- `database/legacy/*.sql` are historical dumps kept for reference; migrations and models are the
  source of truth.
