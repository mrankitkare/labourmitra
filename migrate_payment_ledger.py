"""Prepare or explicitly apply the Razorpay payment ledger migration.

The migration refuses to create the ledger unless the existing accounting
tables are InnoDB and the user/booking primary-key types can be verified.
Run without --apply to inspect the proposed DDL after a local schema preflight.
MySQL DDL may auto-commit, so rollback is best-effort if CREATE TABLE fails.
This script is not run by application imports.
"""

import argparse
import os
import re
from pathlib import Path

import pymysql
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

REQUIRED_ENV = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
REQUIRED_TABLES = (
    "users",
    "bookings",
    "transactions",
    "labour_wallet_transactions",
)
REQUIRED_COLUMNS = {
    "users": {
        "id", "wallet_balance", "pending_payout", "total_earnings", "available",
        "total_jobs",
    },
    "bookings": {
        "id", "customer_id", "labour_id", "booking_status", "visiting_charge",
        "visiting_charge_paid", "estimate_amount", "work_cost_paid",
        "platform_commission", "labour_earnings", "payment_status", "final_work_cost",
    },
    "transactions": {"user_id", "type", "amount", "description"},
    "labour_wallet_transactions": {
        "labour_id", "booking_id", "amount", "transaction_type", "payment_status",
    },
}
PAYMENT_LEDGER_COLUMNS = {
    "id",
    "razorpay_order_id",
    "razorpay_payment_id",
    "user_id",
    "booking_id",
    "purpose",
    "amount_paise",
    "currency",
    "status",
    "created_at",
    "updated_at",
}
INTEGER_TYPES = {"tinyint", "smallint", "mediumint", "int", "bigint"}


def database_config():
    missing = [key for key in REQUIRED_ENV if not os.environ.get(key)]
    if missing:
        raise RuntimeError("Missing DB environment variables: " + ", ".join(missing))

    host = os.environ["DB_HOST"].strip().lower()
    if host not in LOCAL_HOSTS:
        raise RuntimeError("Refusing non-loopback DB_HOST; only local MySQL is allowed.")

    return {
        "host": host,
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "database": os.environ["DB_NAME"],
        "port": int(os.environ.get("DB_PORT", "3306")),
        "cursorclass": pymysql.cursors.DictCursor,
        "connect_timeout": 5,
    }


def _show_create(cursor, table_name):
    quoted = table_name.replace("`", "``")
    cursor.execute("SHOW CREATE TABLE `" + quoted + "`")
    row = cursor.fetchone()
    if not row:
        raise RuntimeError("Could not inspect existing table " + table_name + ".")
    return row


def _integer_primary_key_type(cursor, table_name):
    cursor.execute(
        "SELECT COLUMN_TYPE, DATA_TYPE, COLUMN_KEY, IS_NULLABLE "
        "FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME='id'",
        (table_name,),
    )
    row = cursor.fetchone()
    if not row or row["COLUMN_KEY"] != "PRI" or row["IS_NULLABLE"] != "NO":
        raise RuntimeError(table_name + ".id is not a verified non-null primary key.")
    if row["DATA_TYPE"].lower() not in INTEGER_TYPES:
        raise RuntimeError(table_name + ".id is not an integer key type.")
    column_type = row["COLUMN_TYPE"].lower()
    if not re.fullmatch(r"(?:tinyint|smallint|mediumint|int|bigint)(?:\(\d+\))?(?: unsigned)?", column_type):
        raise RuntimeError(table_name + ".id has an unsupported integer definition.")
    return row["COLUMN_TYPE"]


def preflight(cursor):
    cursor.execute(
        "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE()"
    )
    tables = {row["TABLE_NAME"].lower(): row for row in cursor.fetchall()}

    missing_tables = [name for name in REQUIRED_TABLES if name not in tables]
    if missing_tables:
        raise RuntimeError("Required existing tables are missing: " + ", ".join(missing_tables))

    non_transactional = [
        name for name in REQUIRED_TABLES
        if (tables[name]["ENGINE"] or "").lower() != "innodb"
    ]
    if non_transactional:
        raise RuntimeError(
            "Required accounting tables are not verified InnoDB: "
            + ", ".join(non_transactional)
        )

    for table_name, required in REQUIRED_COLUMNS.items():
        cursor.execute(
            "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s",
            (table_name,),
        )
        actual = {row["COLUMN_NAME"] for row in cursor.fetchall()}
        missing = sorted(required - actual)
        if missing:
            raise RuntimeError(
                table_name + " is missing required columns: " + ", ".join(missing)
            )

    user_id_type = _integer_primary_key_type(cursor, "users")
    booking_id_type = _integer_primary_key_type(cursor, "bookings")

    payment_like_tables = sorted(
        name for name in tables
        if re.search(r"payment|razorpay|order", name)
    )
    existing_payment_schemas = {
        table_name: _show_create(cursor, tables[table_name]["TABLE_NAME"])
        for table_name in payment_like_tables
    }

    return user_id_type, booking_id_type, existing_payment_schemas


def create_statement(user_id_type, booking_id_type):
    return f"""
CREATE TABLE `payment_orders` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `razorpay_order_id` VARCHAR(64) NOT NULL,
    `razorpay_payment_id` VARCHAR(64) NULL,
    `user_id` {user_id_type} NOT NULL,
    `booking_id` {booking_id_type} NULL,
    `purpose` VARCHAR(32) NOT NULL,
    `amount_paise` BIGINT UNSIGNED NOT NULL,
    `currency` CHAR(3) NOT NULL,
    `status` VARCHAR(24) NOT NULL DEFAULT 'created',
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_payment_orders_razorpay_order_id` (`razorpay_order_id`),
    UNIQUE KEY `uq_payment_orders_razorpay_payment_id` (`razorpay_payment_id`),
    KEY `ix_payment_orders_user_status` (`user_id`, `status`),
    KEY `ix_payment_orders_booking_purpose_status` (`booking_id`, `purpose`, `status`),
    CONSTRAINT `fk_payment_orders_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
    CONSTRAINT `fk_payment_orders_booking` FOREIGN KEY (`booking_id`) REFERENCES `bookings` (`id`)
) ENGINE=InnoDB
""".strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="create payment_orders after local schema preflight; omitted means print DDL only",
    )
    args = parser.parse_args()

    connection = pymysql.connect(**database_config())
    try:
        with connection.cursor() as cursor:
            user_id_type, booking_id_type, existing = preflight(cursor)
            statement = create_statement(user_id_type, booking_id_type)
            print("Local schema preflight passed.")
            print(
                "Existing payment/order tables:",
                ", ".join(existing) if existing else "none",
            )
            for table_name, schema in existing.items():
                print("SHOW CREATE TABLE for " + table_name + ":")
                print(next(value for key, value in schema.items() if key != "Table"))
            if "payment_orders" in existing:
                raise RuntimeError(
                    "payment_orders already exists; inspect its DDL and indexes before proceeding."
                )
            print(statement)
            if args.apply:
                cursor.execute(statement)
                connection.commit()
                print("Created payment_orders.")
            else:
                print("Dry run only. No schema changes were made.")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
