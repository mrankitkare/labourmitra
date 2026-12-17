import argparse
import pymysql
import os
from pathlib import Path
from dotenv import load_dotenv

REQUIRED_BOOKING_COLUMNS = {
    "booking_type": "VARCHAR(20) NOT NULL DEFAULT 'full_day'",
    "selected_hours": "INT DEFAULT NULL",
    "applied_rate": "DECIMAL(10,2) DEFAULT NULL",
    "category": "VARCHAR(50) DEFAULT NULL",
    "service_type": "VARCHAR(100) DEFAULT NULL",
    "visiting_charge": "DECIMAL(10,2) DEFAULT 129.00",
    "booking_date": "DATE DEFAULT NULL",
    "commission": "DECIMAL(10,2) DEFAULT 10.00",
    "payment_status": "VARCHAR(50) DEFAULT 'Pending'",
}

# Do not add booking_type or selected_hours here: the current Flask app reads
# and writes both. Legacy worker pricing, tier, and advance fields remain in
# place because dropping them would discard history. The old hourly rate is
# copied to applied_rate before that one redundant booking column is removed.
# MySQL DDL auto-commits, so the explicit confirmation remains required.
DESTRUCTIVE_COLUMN_DROPS = {
    "bookings": ("applied_hourly_rate",),
}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Migrate the legacy schema to the current booking flow. "
            "Cleanup copies applied_hourly_rate to applied_rate before removing "
            "that legacy field; booking_type, selected_hours, worker pricing, "
            "pricing_tier, and advance_amount are preserved."
        )
    )
    parser.add_argument("--apply", action="store_true", help="apply this migration to loopback MySQL")
    parser.add_argument(
        "--confirm-destructive",
        action="store_true",
        help="confirm the listed legacy-column drops after reviewing and backing up the target database",
    )
    args = parser.parse_args(argv)
    if not args.apply:
        print("Dry run only: no database connection or changes were made.")
        print("If applied, this migration drops only bookings.applied_hourly_rate")
        print("after copying its values to applied_rate. It preserves worker pricing,")
        print("booking_type, selected_hours, pricing_tier, and advance_amount.")
        return 0
    if not args.confirm_destructive:
        parser.error("This migration includes destructive or bulk data changes; pass --confirm-destructive after reviewing the schema.")

    load_dotenv(Path(__file__).resolve().with_name(".env"))
    required_db_vars = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
    missing_db_vars = [name for name in required_db_vars if not os.environ.get(name)]
    if missing_db_vars:
        raise RuntimeError("Missing database configuration: " + ", ".join(missing_db_vars))

    db_host = os.environ["DB_HOST"].strip().lower()
    if db_host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Refusing non-loopback DB_HOST; only local MySQL is allowed.")

    DB_CONFIG = {
        "host": db_host,
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "database": os.environ["DB_NAME"],
        "port": int(os.environ.get("DB_PORT", "3306")),
    }

    db = pymysql.connect(**DB_CONFIG)
    try:
        cursor = db.cursor()
        try:
            cursor.execute("SHOW TABLES LIKE 'users'")
            if not cursor.fetchone():
                raise RuntimeError("Required users table is missing.")
            cursor.execute("SHOW TABLES LIKE 'bookings'")
            if not cursor.fetchone():
                raise RuntimeError("Required bookings table is missing.")

            cursor.execute("SHOW COLUMNS FROM users")
            user_columns = {row[0] for row in cursor.fetchall()}
            cursor.execute("SHOW COLUMNS FROM bookings")
            booking_columns = {row[0] for row in cursor.fetchall()}

            if "skill" in user_columns and "category" in user_columns:
                raise RuntimeError("Both users.skill and users.category exist; resolve the mapping before applying.")
            if "status" in booking_columns and "booking_status" in booking_columns:
                raise RuntimeError("Both bookings.status and bookings.booking_status exist; resolve the mapping before applying.")
            if "skill" in user_columns:
                cursor.execute("ALTER TABLE users CHANGE skill category VARCHAR(50) DEFAULT NULL")
            elif "category" not in user_columns:
                cursor.execute("ALTER TABLE users ADD COLUMN category VARCHAR(50) DEFAULT NULL")
            if "visiting_charge" not in user_columns:
                cursor.execute("ALTER TABLE users ADD COLUMN visiting_charge DECIMAL(10,2) DEFAULT 129.00")

            if "status" in booking_columns:
                cursor.execute(
                    "ALTER TABLE bookings CHANGE status booking_status "
                    "VARCHAR(50) DEFAULT 'Pending Platform Charge'"
                )
            elif "booking_status" not in booking_columns:
                cursor.execute(
                    "ALTER TABLE bookings ADD COLUMN booking_status "
                    "VARCHAR(50) DEFAULT 'Pending Platform Charge'"
                )

            for column, definition in REQUIRED_BOOKING_COLUMNS.items():
                if column not in booking_columns:
                    cursor.execute(
                        "ALTER TABLE bookings ADD COLUMN `" + column + "` " + definition
                    )
            if "applied_hourly_rate" in booking_columns:
                cursor.execute(
                    "UPDATE bookings SET applied_rate=applied_hourly_rate "
                    "WHERE applied_hourly_rate IS NOT NULL "
                    "AND (applied_rate IS NULL OR applied_rate=0)"
                )
            if "payment_status" in booking_columns:
                cursor.execute(
                    "ALTER TABLE bookings MODIFY COLUMN payment_status "
                    "VARCHAR(50) DEFAULT 'Pending'"
                )

            # Preserve the established category alias normalization.
            cursor.execute(
                "UPDATE users SET category='Mason' WHERE category='Mason (Raj Mistri)'"
            )

            # Destructive cleanup is deliberately last: the app-required schema
            # is in place before any legacy field is removed. MySQL may commit
            # each ALTER independently; failures must stop and be reconciled.
            for table, columns in DESTRUCTIVE_COLUMN_DROPS.items():
                existing = user_columns if table == "users" else booking_columns
                for column in columns:
                    if column in existing:
                        cursor.execute(
                            "ALTER TABLE `" + table + "` DROP COLUMN `" + column + "`"
                        )
            db.commit()
            print("Migration completed. Review database logs for any DDL auto-commits.")
        finally:
            cursor.close()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
