import pymysql
from migration_safety import database_config, parse_migration_args


def migrate(db_config):
    db = pymysql.connect(**db_config)
    cursor = db.cursor()

    try:
        cursor.execute("DESCRIBE bookings")
        columns = [col[0] for col in cursor.fetchall()]

        if 'applied_hourly_rate' not in columns:
            cursor.execute("ALTER TABLE bookings ADD COLUMN applied_hourly_rate DECIMAL(10, 2) DEFAULT 0.00")
        if 'pricing_tier' not in columns:
            cursor.execute("ALTER TABLE bookings ADD COLUMN pricing_tier VARCHAR(20) DEFAULT NULL")

        # Rename user columns for consistency if requested (User mentioned specific names but current ones work)
        # I will keep the current user column names but ensure logic matches.

        db.commit()
        print("Migration successful: Added tier pricing columns to bookings table.")
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()

def main(argv=None):
    args = parse_migration_args("Add hourly tier pricing columns", argv=argv)
    if args is None:
        return 0
    migrate(database_config(__file__))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
