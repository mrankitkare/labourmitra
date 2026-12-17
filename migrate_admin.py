import argparse
import pymysql
import os
from pathlib import Path
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

def main():
    parser = argparse.ArgumentParser(description='Ensure the admin email column and optionally seed the initial admin account.')
    parser.add_argument("--apply", action="store_true", help="apply this migration to loopback MySQL")
    args = parser.parse_args()
    if not args.apply:
        print("Dry run only: Ensure the admin email column and optionally seed the initial admin account. No database connection or changes were made.")
        return 0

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

    try:
        cursor.execute("ALTER TABLE users ADD COLUMN email VARCHAR(100) UNIQUE DEFAULT NULL")
    except Exception as e:
        pass

    cursor.execute("SELECT id FROM users WHERE role='admin' AND email='ankitkare21@gmail.com'")
    admin = cursor.fetchone()

    if not admin:
        initial_password = os.environ.get("ADMIN_INITIAL_PASSWORD")
        if not initial_password:
            raise RuntimeError(
                "Set ADMIN_INITIAL_PASSWORD before creating the initial admin account."
            )
        try:
            cursor.execute("""
                INSERT INTO users (name, email, mobile, password, role, verification_status)
                VALUES ('Admin', 'ankitkare21@gmail.com', 'N/A_ADMIN', %s, 'admin', 'verified')
            """, (generate_password_hash(initial_password),))
            print("Admin seeded successfully.")
        except Exception as e:
            print("Error seeding admin:", e)
    else:
        print("Admin already exists.")

    db.commit()
    db.close()


if __name__ == "__main__":
    raise SystemExit(main())
