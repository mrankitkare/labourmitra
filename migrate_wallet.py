"""Create wallet/accounting tables and required user balance fields."""

import pymysql

from migration_safety import database_config, parse_migration_args


USER_COLUMNS = {
    "wallet_balance": "DECIMAL(10, 2) NOT NULL DEFAULT 0.00",
    "pending_payout": "DECIMAL(10, 2) NOT NULL DEFAULT 0.00",
    "total_earnings": "DECIMAL(10, 2) NOT NULL DEFAULT 0.00",
    "available": "TINYINT(1) NOT NULL DEFAULT 1",
    "total_jobs": "INT NOT NULL DEFAULT 0",
}


def migrate(db_config):
    db = pymysql.connect(**db_config)
    cursor = db.cursor()
    try:
        cursor.execute("SHOW TABLES LIKE 'users'")
        if not cursor.fetchone():
            raise RuntimeError("Required users table is missing.")

        cursor.execute(
            "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users'"
        )
        user_columns = {row[0] for row in cursor.fetchall()}
        for column, definition in USER_COLUMNS.items():
            if column not in user_columns:
                cursor.execute(
                    "ALTER TABLE users ADD COLUMN `" + column + "` " + definition
                )

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                type ENUM('credit', 'debit') NOT NULL,
                amount DECIMAL(10, 2) NOT NULL,
                description VARCHAR(255),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            ) ENGINE=InnoDB
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS labour_wallet_transactions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                labour_id INT NOT NULL,
                booking_id INT NOT NULL,
                amount DECIMAL(10, 2) NOT NULL,
                transaction_type VARCHAR(24) NOT NULL,
                payment_status VARCHAR(24) NOT NULL DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                KEY ix_labour_wallet_labour_created (labour_id, created_at),
                KEY ix_labour_wallet_booking (booking_id)
            ) ENGINE=InnoDB
        """)
        db.commit()
        print("Wallet and labour accounting schema verified.")
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()


def main(argv=None):
    args = parse_migration_args("Create wallet and labour accounting storage", argv=argv)
    if args is None:
        return 0
    migrate(database_config(__file__))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
