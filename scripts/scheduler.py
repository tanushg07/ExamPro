"""Run periodic jobs once (e.g. from cron or Windows Task Scheduler).

Usage (from the project root)::

    python -m scripts.scheduler

Use this instead of the in-process scheduler when the web app runs with more
than one worker, so that notifications are not sent once per worker.
"""

from datetime import datetime

from app import create_app
from app.notifications import notify_exam_deadline_approaching


def _log(message: str) -> None:
    print(f"[{datetime.now().isoformat(timespec='seconds')}] {message}")


def run_scheduled_tasks() -> None:
    _log("Running scheduled tasks...")
    app = create_app()
    with app.app_context():
        notify_exam_deadline_approaching()
        _log("Sent notifications about upcoming exam deadlines")
    _log("Scheduled tasks complete")


if __name__ == "__main__":
    run_scheduled_tasks()
