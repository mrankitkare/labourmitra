"""Add application payment and payout fields to an existing local schema."""

import pymysql

from migration_safety import database_config, parse_migration_args


BOOKING_COLUMNS = {
    "estimate_amount": "DECIMAL(10,2) DEFAULT NULL",
    "final_work_cost": "DECIMAL(10,2) DEFAULT NULL",
    "visiting_charge_paid": "TINYINT(1) NOT NULL DEFAULT 0",
    "work_cost_paid": "TINYINT(1) NOT NULL DEFAULT 0",
    "platform_commission": "DECIMAL(10,2) NOT NULL DEFAULT 0.00",
    "labour_earnings": "DECIMAL(10,2) NOT NULL DEFAULT 0.00",
    "payout_status": "VARCHAR(20) NOT NULL DEFAULT 'pending'",
    "payout_date": "DATETIME DEFAULT NULL",
    "payout_reference": "VARCHAR(255) DEFAULT NULL",
    "admin_note": "TEXT NULL",
}


def ensure_column(cursor, table, column, definition):
    cursor.execute(
        "SELECT 1 FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME=%s",
        (table, column),
    )
    if not cursor.fetchone():
        cursor.execute(
            "ALTER TABLE `" + table + "` ADD COLUMN `" + column + "` " + definition
        )


def migrate(db_config):
    db = pymysql.connect(**db_config)
    cursor = db.cursor()
    try:
        for table in ("users", "bookings"):
            cursor.execute("SHOW TABLES LIKE %s", (table,))
            if not cursor.fetchone():
                raise RuntimeError("Required " + table + " table is missing.")

        for column, definition in BOOKING_COLUMNS.items():
            ensure_column(cursor, "bookings", column, definition)

        # Wallet balance is maintained by migrate_wallet.py, but ensure it is
        # available when this migration is used independently.
        ensure_column(
            cursor,
            "users",
            "wallet_balance",
            "DECIMAL(10,2) NOT NULL DEFAULT 0.00",
        )

        cursor.execute(
            "SELECT 1 FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='bookings' "
            "AND COLUMN_NAME='booking_status'"
        )
        if cursor.fetchone():
            cursor.execute(
                "UPDATE bookings SET booking_status='Pending Payment' "
                "WHERE booking_status='Pending Platform Charge'"
            )

        db.commit()
        print("Payment and payout columns verified.")
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()


def main(argv=None):
    args = parse_migration_args(
        "Add payment accounting and payout fields",
        argv=argv,
    )
    if args is None:
        return 0
    migrate(database_config(__file__))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
