"""Initialize an empty database from the optional local database.sql bootstrap."""

import pymysql
from pathlib import Path

from migration_safety import database_config, parse_migration_args

ROOT = Path(__file__).resolve().parent


def init_db(db_config, sql_path):
    if not sql_path.is_file():
        raise FileNotFoundError(
            "database.sql is required for initialization but is absent from the project root."
        )
    sql_script = sql_path.read_text(encoding="utf-8")
    conn = None
    cursor = None
    try:
        conn = pymysql.connect(**db_config)
        cursor = conn.cursor()
        # This bootstrap parser expects ordinary DDL without stored routines.
        for command in sql_script.split(";"):
            if command.strip():
                cursor.execute(command)
        conn.commit()
        print("Database initialized successfully.")
    except Exception:
        if conn is not None:
            conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def main(argv=None):
    args = parse_migration_args(
        "Initialize an empty database from database.sql",
        destructive=True,
        argv=argv,
    )
    if args is None:
        return 0
    init_db(
        database_config(
            __file__,
            required=("DB_HOST", "DB_USER", "DB_PASSWORD"),
        ),
        ROOT / "database.sql",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
