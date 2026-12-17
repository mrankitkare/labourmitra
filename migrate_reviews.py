"""Create transaction-safe review storage and rating summary columns."""

import pymysql

from migration_safety import database_config, parse_migration_args


def ensure_user_column(cursor, name, definition):
    cursor.execute(
        "SELECT 1 FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' AND COLUMN_NAME=%s",
        (name,),
    )
    if not cursor.fetchone():
        cursor.execute("ALTER TABLE users ADD COLUMN `" + name + "` " + definition)


def migrate(db_config):
    db = pymysql.connect(**db_config)
    cursor = db.cursor()
    try:
        for table in ("users", "bookings"):
            cursor.execute("SHOW TABLES LIKE %s", (table,))
            if not cursor.fetchone():
                raise RuntimeError("Required " + table + " table is missing.")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INT AUTO_INCREMENT PRIMARY KEY,
                booking_id INT NOT NULL,
                customer_id INT NOT NULL,
                labour_id INT NOT NULL,
                rating TINYINT UNSIGNED NOT NULL,
                comment TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_reviews_booking (booking_id),
                KEY ix_reviews_labour_created (labour_id, created_at)
            ) ENGINE=InnoDB
        """)
        ensure_user_column(
            cursor, "average_rating", "DECIMAL(3,2) NOT NULL DEFAULT 0.00"
        )
        ensure_user_column(cursor, "total_reviews", "INT NOT NULL DEFAULT 0")
        db.commit()
        print("Review storage and user rating summaries verified.")
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()


def main(argv=None):
    args = parse_migration_args("Create review storage and user rating columns", argv=argv)
    if args is None:
        return 0
    migrate(database_config(__file__))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
