"""Create all tables from the SQLAlchemy models.

Usage (from the project root)::

    python -m scripts.create_db
"""

from sqlalchemy import inspect

from app import create_app, db


def create_db_tables() -> None:
    app = create_app()
    with app.app_context():
        db.create_all()
        tables = inspect(db.engine).get_table_names()
        print("Created tables:")
        for table in sorted(tables):
            print(f" - {table}")
        if "users" in tables:
            print("Database initialisation complete.")
        else:
            print("Warning: the 'users' table was not created.")


if __name__ == "__main__":
    create_db_tables()
