import argparse
import pymysql
import os
from pathlib import Path
from dotenv import load_dotenv

def main():
    parser = argparse.ArgumentParser(description='Add location/matching fields, alter the labour foreign key, and create rejection tracking.')
    parser.add_argument("--apply", action="store_true", help="apply this migration to loopback MySQL")
    parser.add_argument("--confirm-destructive", action="store_true", help="confirm schema/data removal or bulk data updates")
    args = parser.parse_args()
    if not args.apply:
        print("Dry run only: Add location/matching fields, alter the labour foreign key, and create rejection tracking. No database connection or changes were made.")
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

    try:
        db = pymysql.connect(**DB_CONFIG)
        cursor = db.cursor()

        try: cursor.execute("ALTER TABLE users ADD COLUMN latitude DECIMAL(10,8) DEFAULT NULL")
        except Exception as e: print("latitude:", e)

        try: cursor.execute("ALTER TABLE users ADD COLUMN longitude DECIMAL(11,8) DEFAULT NULL")
        except Exception as e: print("longitude:", e)

        # Drop existing foreign key before modifying the column to avoid errors in strict mode
        try:
            cursor.execute("""
                SELECT CONSTRAINT_NAME
                FROM information_schema.KEY_COLUMN_USAGE
                WHERE TABLE_NAME = 'bookings' AND COLUMN_NAME = 'labour_id' AND TABLE_SCHEMA = DATABASE()
                  AND CONSTRAINT_NAME != 'PRIMARY' AND REFERENCED_TABLE_NAME IS NOT NULL
            """)
            fk = cursor.fetchone()
            if fk:
                cursor.execute(f"ALTER TABLE bookings DROP FOREIGN KEY {fk[0]}")
        except Exception as e: print("drop fk:", e)

        try: cursor.execute("ALTER TABLE bookings MODIFY COLUMN labour_id INT NULL")
        except Exception as e: print("labour_id:", e)

        try: cursor.execute("ALTER TABLE bookings ADD CONSTRAINT fk_labour FOREIGN KEY (labour_id) REFERENCES users(id) ON DELETE CASCADE")
        except Exception as e: print("add fk:", e)

        try: cursor.execute("ALTER TABLE bookings ADD COLUMN customer_latitude DECIMAL(10,8) DEFAULT NULL")
        except Exception as e: print("c_lat:", e)

        try: cursor.execute("ALTER TABLE bookings ADD COLUMN customer_longitude DECIMAL(11,8) DEFAULT NULL")
        except Exception as e: print("c_lng:", e)

        try: cursor.execute("ALTER TABLE bookings ADD COLUMN assigned_at DATETIME DEFAULT NULL")
        except Exception as e: print("assigned_at:", e)

        # We might need a table to track which labour rejected or timed out
        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS booking_rejections (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    booking_id INT NOT NULL,
                    labour_id INT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
                    FOREIGN KEY (labour_id) REFERENCES users(id) ON DELETE CASCADE
                )
            """)
        except Exception as e: print("rejections table:", e)

        # The Flask matching and acceptance routes require this table.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS labour_requests (
                id INT AUTO_INCREMENT PRIMARY KEY,
                booking_id INT NOT NULL,
                labour_id INT NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_labour_requests_booking_labour (booking_id, labour_id),
                KEY ix_labour_requests_labour_status (labour_id, status),
                KEY ix_labour_requests_booking_status (booking_id, status)
            ) ENGINE=InnoDB
        """)

        db.commit()
        db.close()
        print("Migration successful")
    except Exception as e:
        print(e)


if __name__ == "__main__":
    raise SystemExit(main())
