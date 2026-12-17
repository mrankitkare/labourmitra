import pymysql
from migration_safety import database_config, parse_migration_args


def migrate(db_config):
    db = pymysql.connect(**db_config)
    cursor = db.cursor()

    try:
        # Update users table
        cursor.execute("ALTER TABLE users CHANGE COLUMN base_rate full_day_rate DECIMAL(10, 2) DEFAULT 0.00")
        cursor.execute("ALTER TABLE users ADD COLUMN per_hour_rate DECIMAL(10, 2) DEFAULT 0.00")
        cursor.execute("ALTER TABLE users CHANGE COLUMN current_rate current_full_day_rate DECIMAL(10, 2) DEFAULT 0.00")
        cursor.execute("ALTER TABLE users ADD COLUMN current_hourly_rate DECIMAL(10, 2) DEFAULT 0.00")
        cursor.execute("ALTER TABLE users ADD COLUMN hour_min_rate DECIMAL(10, 2) DEFAULT 0.00")
        cursor.execute("ALTER TABLE users ADD COLUMN hour_max_rate DECIMAL(10, 2) DEFAULT 0.00")
        cursor.execute("ALTER TABLE users ADD COLUMN proposed_hourly_rate DECIMAL(10, 2) DEFAULT 0.00")

        # Update bookings table
        cursor.execute("ALTER TABLE bookings ADD COLUMN booking_type ENUM('full_day', 'hourly') DEFAULT 'full_day'")
        cursor.execute("ALTER TABLE bookings ADD COLUMN selected_hours INT DEFAULT 0")
        cursor.execute("ALTER TABLE bookings ADD COLUMN start_time TIME NULL")
        cursor.execute("ALTER TABLE bookings ADD COLUMN end_time TIME NULL")

        db.commit()
        print("Migration successful: Added hourly booking support to users and bookings tables.")
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()

def main(argv=None):
    args = parse_migration_args(
        "Rename legacy labour rate columns and add hourly booking columns",
        destructive=True,
        argv=argv,
    )
    if args is None:
        return 0
    migrate(database_config(__file__, cursorclass=pymysql.cursors.DictCursor))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
