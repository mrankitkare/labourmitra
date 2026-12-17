import argparse
import pymysql
import os
from pathlib import Path
from dotenv import load_dotenv

def main():
    parser = argparse.ArgumentParser(description='Add verification fields and update existing labour verification statuses.')
    parser.add_argument("--apply", action="store_true", help="apply this migration to loopback MySQL")
    parser.add_argument("--confirm-destructive", action="store_true", help="confirm schema/data removal or bulk data updates")
    args = parser.parse_args()
    if not args.apply:
        print("Dry run only: Add verification fields and update existing labour verification statuses. No database connection or changes were made.")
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
    cursor = db.cursor()

    try: cursor.execute("ALTER TABLE users ADD COLUMN aadhaar_number VARCHAR(20) DEFAULT NULL")
    except: pass

    try: cursor.execute("ALTER TABLE users ADD COLUMN profile_photo VARCHAR(255) DEFAULT NULL")
    except: pass

    try: cursor.execute("ALTER TABLE users ADD COLUMN id_proof_type VARCHAR(50) DEFAULT NULL")
    except: pass

    try: cursor.execute("ALTER TABLE users ADD COLUMN id_proof_image VARCHAR(255) DEFAULT NULL")
    except: pass

    cursor.execute(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' "
        "AND COLUMN_NAME='verification_status'"
    )
    if not cursor.fetchone():
        cursor.execute(
            "ALTER TABLE users ADD COLUMN verification_status "
            "VARCHAR(20) NOT NULL DEFAULT 'pending'"
        )
    else:
        cursor.execute(
            "ALTER TABLE users MODIFY COLUMN verification_status "
            "VARCHAR(20) NOT NULL DEFAULT 'pending'"
        )

    # Legacy "verified" defaults were not an admin review. Require a real
    # review before those labour accounts become eligible for matching.
    cursor.execute(
        "UPDATE users SET verification_status='pending' WHERE role='labour' "
        "AND (verification_status IS NULL OR LOWER(verification_status)='verified')"
    )

    db.commit()
    db.close()
    print("Migration done")


if __name__ == "__main__":
    raise SystemExit(main())
