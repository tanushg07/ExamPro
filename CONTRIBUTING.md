# Contributing

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
make install-dev
pre-commit install
```

## Workflow

1. Branch from `main`: `git checkout -b feature/short-description`.
2. Keep changes focused. One concern per pull request.
3. Add or update tests for any behaviour change. Bug fixes should include a test that fails
   without the fix.
4. Run `make check` before pushing. CI runs the same checks.
5. Open a pull request describing *what* changed and *why*.

## Code standards

- **Formatting:** black (line length 88). Run `make format`.
- **Linting:** flake8 with the settings in `.flake8`. Do not add `# noqa` without a reason.
- **Configuration:** read settings from environment variables in `config.py`. Never hardcode
  credentials, hostnames, or keys.
- **Database access:** use `db.session.get(Model, id)` and `text()` for raw SQL. Prefer SQLAlchemy
  expressions over string SQL.
- **Errors:** catch specific exceptions. Use `logger` rather than `print`.
- **Templates:** keep logic in views, not in templates.

## Secrets

Never commit `.env`, database files, or credentials. If a secret is committed by mistake, rotate
it immediately; removing the file is not enough because it remains in git history.
