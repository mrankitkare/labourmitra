import argparse
import pymysql
import os
from pathlib import Path
from dotenv import load_dotenv

def main():
    parser = argparse.ArgumentParser(description='Create disputes/settings structures and add the blocked-account flag.')
    parser.add_argument("--apply", action="store_true", help="apply this migration to loopback MySQL")
    args = parser.parse_args()
    if not args.apply:
        print("Dry run only: Create disputes/settings structures and add the blocked-account flag. No database connection or changes were made.")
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
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS disputes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            booking_id INT NOT NULL,
            raised_by INT NOT NULL,
            customer_or_labour VARCHAR(10),
            reason TEXT,
            status VARCHAR(20) DEFAULT 'open',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)
        print("Disputes table created")
    except Exception as e:
        print(e)

    try:
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            setting_key VARCHAR(50) PRIMARY KEY,
            setting_value VARCHAR(255)
        )
        """)
        cursor.execute("INSERT IGNORE INTO settings (setting_key, setting_value) VALUES ('visiting_charge', '129')")
        cursor.execute("INSERT IGNORE INTO settings (setting_key, setting_value) VALUES ('commission_percent', '15')")
        print("Settings table created")
    except Exception as e:
        print(e)

    try:
        cursor.execute("ALTER TABLE users ADD COLUMN is_blocked TINYINT(1) DEFAULT 0")
    except Exception as e:
        pass

    # The authenticated call-request API and admin view depend on this table.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS call_requests (
            id INT AUTO_INCREMENT PRIMARY KEY,
            booking_id INT NOT NULL,
            requester_id INT NOT NULL,
            receiver_id INT NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            KEY ix_call_requests_booking_status (booking_id, status),
            KEY ix_call_requests_created (created_at)
        ) ENGINE=InnoDB
    """)

    db.commit()
    db.close()
    print("Migration completed.")


if __name__ == "__main__":
    raise SystemExit(main())
