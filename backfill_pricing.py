import pymysql
from migration_safety import database_config, parse_migration_args

CATEGORY_PRICING = {
    "Electrician": {"base": 1000, "min": 900, "max": 1200},
    "Plumber": {"base": 900, "min": 800, "max": 1100},
    "Helper": {"base": 600, "min": 500, "max": 800},
    "Carpenter": {"base": 950, "min": 850, "max": 1150},
    "Painter": {"base": 850, "min": 750, "max": 1050}
}

def update_existing_labours(db_config):
    db = pymysql.connect(**db_config)
    cursor = db.cursor()

    try:
        # Fetch all labours that have 0 base_rate
        cursor.execute("SELECT id, skill FROM users WHERE role='labour' AND base_rate=0.00")
        labours = cursor.fetchall()

        for labour in labours:
            skill = labour['skill']
            if skill in CATEGORY_PRICING:
                p = CATEGORY_PRICING[skill]
                cursor.execute("""
                    UPDATE users
                    SET base_rate=%s, min_rate=%s, max_rate=%s, current_rate=%s
                    WHERE id=%s
                """, (p['base'], p['min'], p['max'], p['base'], labour['id']))

        db.commit()
        print(f"Updated {len(labours)} existing labourers with default pricing.")
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()

def main(argv=None):
    args = parse_migration_args(
        "Backfill default day rates for labour accounts with zero rates",
        destructive=True,
        argv=argv,
    )
    if args is None:
        return 0
    update_existing_labours(
        database_config(__file__, cursorclass=pymysql.cursors.DictCursor)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
