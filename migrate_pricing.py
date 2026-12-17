"""Add the booking pricing fields required by the current Flask app."""

import pymysql

from migration_safety import database_config, parse_migration_args


BOOKING_COLUMNS = {
    "booking_type": "VARCHAR(20) NOT NULL DEFAULT 'full_day'",
    "selected_hours": "INT DEFAULT NULL",
    "applied_rate": "DECIMAL(10,2) DEFAULT NULL",
}


def migrate(db_config):
    db = pymysql.connect(**db_config)
    cursor = db.cursor()
    try:
        cursor.execute("SHOW TABLES LIKE 'bookings'")
        if not cursor.fetchone():
            raise RuntimeError("Required bookings table is missing.")
        cursor.execute(
            "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='bookings'"
        )
        columns = {row[0] for row in cursor.fetchall()}
        for column, definition in BOOKING_COLUMNS.items():
            if column not in columns:
                cursor.execute(
                    "ALTER TABLE bookings ADD COLUMN `" + column + "` " + definition
                )
        db.commit()
        print("Booking pricing columns verified.")
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()


def main(argv=None):
    args = parse_migration_args(
        "Add the booking pricing fields required by the application",
        destructive=True,
        argv=argv,
    )
    if args is None:
        return 0
    migrate(database_config(__file__))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
