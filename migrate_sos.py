"""Create SOS alert tables and the explicit labour location-sharing flag.

Dry-run by default. Applying this migration adds schema only; it does not
insert, update, delete, or copy user or emergency data.
"""

import pymysql

from migration_safety import database_config, parse_migration_args


BASE_TABLE_COLUMNS = {
    "users": {"id", "role"},
    "bookings": {"id", "customer_id", "labour_id"},
}
ALERT_COLUMNS = {
    "id", "user_id", "user_role", "booking_id", "request_token", "latitude",
    "longitude", "location_accuracy_m", "location_captured_at", "status",
    "created_at", "updated_at", "acknowledged_at", "acknowledged_by_admin_id",
    "resolved_at", "resolved_by_admin_id",
}
HISTORY_COLUMNS = {
    "id", "alert_id", "from_status", "to_status", "changed_by_user_id",
    "changed_by_role", "changed_at",
}


def _table_columns(cursor, table_name):
    cursor.execute(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s",
        (table_name,),
    )
    return {row["COLUMN_NAME"] for row in cursor.fetchall()}


def _validate_base_schema(cursor):
    cursor.execute(
        "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN ('users','bookings')"
    )
    tables = {row["TABLE_NAME"]: row for row in cursor.fetchall()}
    for table_name, required_columns in BASE_TABLE_COLUMNS.items():
        table = tables.get(table_name)
        if not table or str(table.get("ENGINE") or "").lower() != "innodb":
            raise RuntimeError(table_name + " must exist and use InnoDB before SOS setup.")
        if not required_columns.issubset(_table_columns(cursor, table_name)):
            raise RuntimeError(table_name + " is missing columns required by SOS setup.")


def _validate_created_table(cursor, table_name, required_columns):
    cursor.execute(
        "SELECT ENGINE FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s",
        (table_name,),
    )
    table = cursor.fetchone()
    if not table or str(table.get("ENGINE") or "").lower() != "innodb":
        raise RuntimeError(table_name + " must use InnoDB.")
    missing = required_columns - _table_columns(cursor, table_name)
    if missing:
        raise RuntimeError(
            table_name + " is missing required columns: " + ", ".join(sorted(missing))
        )


def apply_migration(cursor):
    """Apply the schema-only SOS setup and verify its required columns."""
    _validate_base_schema(cursor)

    user_columns = _table_columns(cursor, "users")
    if "location_sharing_enabled" not in user_columns:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN location_sharing_enabled "
            "TINYINT(1) NOT NULL DEFAULT 0"
        )
    else:
        cursor.execute(
            "SELECT DATA_TYPE FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' "
            "AND COLUMN_NAME='location_sharing_enabled'"
        )
        column = cursor.fetchone()
        if not column or str(column.get("DATA_TYPE") or "").lower() != "tinyint":
            raise RuntimeError("users.location_sharing_enabled has an incompatible type.")

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS emergency_alerts (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            user_id INT NOT NULL,
            user_role ENUM('customer','labour') NOT NULL,
            booking_id INT NULL,
            request_token CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
            latitude DECIMAL(10,8) NULL,
            longitude DECIMAL(11,8) NULL,
            location_accuracy_m DECIMAL(10,2) NULL,
            location_captured_at DATETIME NULL,
            status ENUM('Active','Acknowledged','Resolved') NOT NULL DEFAULT 'Active',
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            acknowledged_at DATETIME NULL,
            acknowledged_by_admin_id INT NULL,
            resolved_at DATETIME NULL,
            resolved_by_admin_id INT NULL,
            PRIMARY KEY (id),
            UNIQUE KEY uq_emergency_user_request (user_id, request_token),
            KEY ix_emergency_status_created (status, created_at),
            KEY ix_emergency_user_status (user_id, status, id),
            KEY ix_emergency_booking (booking_id),
            CONSTRAINT fk_emergency_user FOREIGN KEY (user_id)
                REFERENCES users (id) ON DELETE RESTRICT,
            CONSTRAINT fk_emergency_booking FOREIGN KEY (booking_id)
                REFERENCES bookings (id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS emergency_alert_status_history (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            alert_id BIGINT UNSIGNED NOT NULL,
            from_status ENUM('Active','Acknowledged','Resolved') NULL,
            to_status ENUM('Active','Acknowledged','Resolved') NOT NULL,
            changed_by_user_id INT NOT NULL,
            changed_by_role ENUM('customer','labour','admin') NOT NULL,
            changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            KEY ix_emergency_history_alert_time (alert_id, changed_at),
            CONSTRAINT fk_emergency_history_alert FOREIGN KEY (alert_id)
                REFERENCES emergency_alerts (id) ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )

    _validate_created_table(cursor, "emergency_alerts", ALERT_COLUMNS)
    _validate_created_table(cursor, "emergency_alert_status_history", HISTORY_COLUMNS)


def main(argv=None):
    args = parse_migration_args(
        "Create the SOS emergency-alert schema and default-off labour location sharing",
        argv=argv,
    )
    if args is None:
        return 0

    config = database_config(
        __file__, cursorclass=pymysql.cursors.DictCursor
    )
    connection = pymysql.connect(**config, connect_timeout=5)
    try:
        with connection.cursor() as cursor:
            apply_migration(cursor)
        connection.commit()
        print("SOS emergency-alert schema created or verified.")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
