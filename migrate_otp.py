import argparse
import pymysql
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
REQUIRED_ENV = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def database_config():
    load_dotenv(ROOT / ".env")
    missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Missing database configuration: " + ", ".join(missing))

    host = os.environ["DB_HOST"].strip().lower()
    if host not in LOCAL_HOSTS:
        raise RuntimeError("Refusing non-loopback DB_HOST; only local MySQL is allowed.")
    return {
        "host": host,
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "database": os.environ["DB_NAME"],
        "port": int(os.environ.get("DB_PORT", "3306")),
    }

OTP_COLUMN_DDL = {
    "otp_code": "VARCHAR(10) DEFAULT NULL",
    "otp_expiry": "DATETIME DEFAULT NULL",
    "failed_otp_attempts": "INT DEFAULT 0",
}


def inspect_otp_columns(cursor):
    cursor.execute(
        "SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH "
        "FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' "
        "AND COLUMN_NAME IN ('otp_code', 'otp_expiry', 'failed_otp_attempts')"
    )
    return {row["COLUMN_NAME"]: row for row in cursor.fetchall()}


def validate_otp_columns(columns):
    otp_code = columns.get("otp_code")
    if (
        not otp_code
        or otp_code["DATA_TYPE"].lower() not in {"char", "varchar"}
        or int(otp_code["CHARACTER_MAXIMUM_LENGTH"] or 0) < 10
    ):
        raise RuntimeError("users.otp_code must be CHAR/VARCHAR with capacity >= 10.")

    expiry = columns.get("otp_expiry")
    if not expiry or expiry["DATA_TYPE"].lower() != "datetime":
        raise RuntimeError("users.otp_expiry must be DATETIME.")

    attempts = columns.get("failed_otp_attempts")
    if not attempts or attempts["DATA_TYPE"].lower() not in {
        "tinyint", "smallint", "mediumint", "int", "bigint",
    }:
        raise RuntimeError("users.failed_otp_attempts must be an integer column.")


def migrate_otp_columns(cursor):
    columns = inspect_otp_columns(cursor)
    for column_name, definition in OTP_COLUMN_DDL.items():
        if column_name not in columns:
            cursor.execute(
                "ALTER TABLE users ADD COLUMN `" + column_name + "` " + definition
            )
    validate_otp_columns(inspect_otp_columns(cursor))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Prepare or apply the OTP schema migration.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="apply the OTP column migration to loopback MySQL",
    )
    args = parser.parse_args(argv)
    if not args.apply:
        print("Dry run only: would verify the OTP columns; no database connection or changes were made.")
        return 0

    db = pymysql.connect(**database_config())
    cursor = db.cursor()
    try:
        migrate_otp_columns(cursor)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()
    print("OTP schema verified and required columns are present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
