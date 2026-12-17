"""Prepare or explicitly apply the additive OTP rate-limit table migration."""

import argparse
import os
from pathlib import Path

import pymysql
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent
REQUIRED_ENV = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
TABLE_NAME = "otp_security_limits"
REQUIRED_COLUMNS = {
    "scope_type",
    "scope_hash",
    "purpose",
    "window_started_at",
    "send_count",
    "last_sent_at",
    "challenge_hash",
    "challenge_expires_at",
    "failed_attempts",
    "consumed",
}
EXPECTED_COLUMN_TYPES = {
    "scope_type": ("varchar", 8),
    "scope_hash": ("char", 64),
    "purpose": ("varchar", 32),
    "window_started_at": ("datetime", None),
    "send_count": ("smallint", None),
    "last_sent_at": ("datetime", None),
    "challenge_hash": ("char", 64),
    "challenge_expires_at": ("datetime", None),
    "failed_attempts": ("smallint", None),
    "consumed": ("tinyint", None),
}


def database_config():
    missing = [key for key in REQUIRED_ENV if not os.environ.get(key)]
    if missing:
        raise RuntimeError("Missing DB environment variables: " + ", ".join(missing))

    host = os.environ["DB_HOST"].strip().lower()
    if host not in LOCAL_HOSTS:
        raise RuntimeError("Refusing non-loopback DB_HOST; only local MySQL is allowed.")

    return {
        "host": host,
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "database": os.environ["DB_NAME"],
        "port": int(os.environ.get("DB_PORT", "3306")),
        "cursorclass": pymysql.cursors.DictCursor,
        "connect_timeout": 5,
    }


def apply_migration(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS otp_security_limits (
            scope_type VARCHAR(8) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
            scope_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
            purpose VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
            window_started_at DATETIME NOT NULL,
            send_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
            last_sent_at DATETIME NULL,
            challenge_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
            challenge_expires_at DATETIME NULL,
            failed_attempts SMALLINT UNSIGNED NOT NULL DEFAULT 0,
            consumed TINYINT(1) NOT NULL DEFAULT 0,
            PRIMARY KEY (scope_type, scope_hash, purpose),
            KEY idx_otp_security_limits_expiry (challenge_expires_at),
            KEY idx_otp_security_limits_window (window_started_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    cursor.execute(
        "SELECT ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s",
        (TABLE_NAME,),
    )
    table = cursor.fetchone()
    if not table or str(table.get("ENGINE") or "").lower() != "innodb":
        raise RuntimeError("otp_security_limits must use InnoDB.")

    cursor.execute(
        "SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH "
        "FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s",
        (TABLE_NAME,),
    )
    columns = {row["COLUMN_NAME"]: row for row in cursor.fetchall()}
    if not REQUIRED_COLUMNS.issubset(columns):
        raise RuntimeError("otp_security_limits is missing required columns.")
    for name, (expected_type, expected_length) in EXPECTED_COLUMN_TYPES.items():
        column = columns[name]
        actual_type = str(column.get("DATA_TYPE") or "").lower()
        if actual_type != expected_type:
            raise RuntimeError(
                "otp_security_limits has an incompatible " + name + " column."
            )
        if (
            expected_length is not None
            and int(column.get("CHARACTER_MAXIMUM_LENGTH") or 0) < expected_length
        ):
            raise RuntimeError(
                "otp_security_limits has an undersized " + name + " column."
            )

    cursor.execute(
        "SELECT COLUMN_NAME FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s "
        "AND INDEX_NAME='PRIMARY' ORDER BY SEQ_IN_INDEX",
        (TABLE_NAME,),
    )
    primary_key = [row["COLUMN_NAME"] for row in cursor.fetchall()]
    if primary_key != ["scope_type", "scope_hash", "purpose"]:
        raise RuntimeError(
            "otp_security_limits must have its composite primary key."
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="apply the additive migration to loopback MySQL",
    )
    args = parser.parse_args(argv)
    if not args.apply:
        print(
            "Dry run only: creates otp_security_limits as an InnoDB table; "
            "no database connection or changes were made."
        )
        return 0

    load_dotenv(ROOT / ".env")
    config = database_config()
    db = pymysql.connect(**config)
    cursor = db.cursor()
    try:
        apply_migration(cursor)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()
    print("OTP rate-limit table verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
