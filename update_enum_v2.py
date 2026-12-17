import pymysql
from migration_safety import database_config, parse_migration_args


def update_schema(db_config):
    db = pymysql.connect(**db_config)
    cursor = db.cursor()
    try:
        print("Updating status enum to include 'In Progress' and 'Cancelled'...")
        cursor.execute("""
            ALTER TABLE bookings
            MODIFY COLUMN status ENUM(
                'Pending Platform Charge',
                'Awaiting Labour Response',
                'Confirmed',
                'In Progress',
                'Completed',
                'Rejected & Refunded',
                'Cancelled'
            )
            DEFAULT 'Pending Platform Charge'
        """)
        db.commit()
        print("Schema update complete.")
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()

def main(argv=None):
    args = parse_migration_args(
        "Replace the legacy bookings.status enum values",
        destructive=True,
        argv=argv,
    )
    if args is None:
        return 0
    update_schema(database_config(__file__, cursorclass=pymysql.cursors.DictCursor))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
