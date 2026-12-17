"""Add complaint/dispute records and user language preference (dry-run by default)."""

import re

import pymysql

from migration_safety import database_config, parse_migration_args


def _table_details(cursor, table_name):
    cursor.execute(
        "SELECT t.ENGINE, c.COLUMN_TYPE FROM information_schema.TABLES t "
        "JOIN information_schema.COLUMNS c ON c.TABLE_SCHEMA=t.TABLE_SCHEMA "
        "AND c.TABLE_NAME=t.TABLE_NAME AND c.COLUMN_NAME='id' "
        "WHERE t.TABLE_SCHEMA=DATABASE() AND t.TABLE_NAME=%s",
        (table_name,),
    )
    return cursor.fetchone()


def _safe_id_type(cursor, table_name):
    details = _table_details(cursor, table_name)
    if not details or str(details.get("ENGINE") or "").lower() != "innodb":
        raise RuntimeError(table_name + " must exist, have an id column, and use InnoDB.")
    column_type = str(details.get("COLUMN_TYPE") or "").lower()
    if not re.fullmatch(r"(?:tinyint|smallint|mediumint|int|bigint)(?: unsigned)?", column_type):
        raise RuntimeError(table_name + ".id has an unsupported type for complaint references.")
    return column_type


def _ensure_language_column(cursor):
    cursor.execute(
        "SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' "
        "AND COLUMN_NAME='language_preference'"
    )
    column = cursor.fetchone()
    if not column:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN language_preference "
            "VARCHAR(5) NULL DEFAULT NULL"
        )
    elif str(column.get("DATA_TYPE") or "").lower() not in {"varchar", "char"}:
        raise RuntimeError("users.language_preference has an incompatible type.")
    elif int(column.get("CHARACTER_MAXIMUM_LENGTH") or 0) < 2:
        raise RuntimeError("users.language_preference is too short for supported locales.")


def apply_migration(cursor):
    """Create the additive complaint tables and ensure language preference exists."""
    user_id_type = _safe_id_type(cursor, "users")
    booking_id_type = _safe_id_type(cursor, "bookings")
    _ensure_language_column(cursor)

    cursor.execute(
        f"""
        CREATE TABLE IF NOT EXISTS complaints (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            booking_id {booking_id_type} NOT NULL,
            reporter_user_id {user_id_type} NOT NULL,
            reporter_role ENUM('customer','labour') NOT NULL,
            category ENUM('Payment Issue','Service Quality','Behaviour','Safety','Other') NOT NULL,
            description TEXT NOT NULL,
            evidence_filename VARCHAR(255) NULL,
            status ENUM('Open','In Review','Resolved','Rejected') NOT NULL DEFAULT 'Open',
            resolution_notes TEXT NULL,
            resolved_by_admin_id {user_id_type} NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            KEY ix_complaints_reporter_status (reporter_user_id, status, created_at),
            KEY ix_complaints_booking (booking_id),
            KEY ix_complaints_status_created (status, created_at),
            CONSTRAINT fk_complaint_booking FOREIGN KEY (booking_id)
                REFERENCES bookings (id) ON DELETE RESTRICT,
            CONSTRAINT fk_complaint_reporter FOREIGN KEY (reporter_user_id)
                REFERENCES users (id) ON DELETE RESTRICT,
            CONSTRAINT fk_complaint_admin FOREIGN KEY (resolved_by_admin_id)
                REFERENCES users (id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    cursor.execute(
        f"""
        CREATE TABLE IF NOT EXISTS complaint_status_history (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            complaint_id BIGINT UNSIGNED NOT NULL,
            from_status ENUM('Open','In Review','Resolved','Rejected') NULL,
            to_status ENUM('Open','In Review','Resolved','Rejected') NOT NULL,
            changed_by_user_id {user_id_type} NOT NULL,
            changed_by_role ENUM('customer','labour','admin') NOT NULL,
            note TEXT NULL,
            changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            KEY ix_complaint_history_time (complaint_id, changed_at),
            CONSTRAINT fk_complaint_history_record FOREIGN KEY (complaint_id)
                REFERENCES complaints (id) ON DELETE RESTRICT,
            CONSTRAINT fk_complaint_history_actor FOREIGN KEY (changed_by_user_id)
                REFERENCES users (id) ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )


def main(argv=None):
    args = parse_migration_args(
        "Add complaint resolution tables and language preference", argv=argv
    )
    if args is None:
        return 0
    connection = pymysql.connect(
        **database_config(__file__, cursorclass=pymysql.cursors.DictCursor),
        connect_timeout=5,
    )
    try:
        with connection.cursor() as cursor:
            apply_migration(cursor)
        connection.commit()
        print("Complaint tables and language preference created or verified.")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
