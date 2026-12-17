"""Create the first LabourMitra admin in the fresh local test database.

This utility does not create or alter schema. It prompts for account details
at runtime and refuses every database except labourmitra_fresh_review on a
loopback host.
"""

import getpass
import os
import re
from pathlib import Path

import pymysql
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash


PROJECT_ROOT = Path(__file__).resolve().parent
TARGET_DATABASE = "labourmitra_fresh_review"
ADMIN_LOCK_NAME = "labourmitra_first_admin_bootstrap"
ADMIN_MOBILE_SENTINEL = "N/A_ADMIN"  # Existing migration's non-contact admin value.
LOCAL_DATABASE_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _local_database_config():
    load_dotenv(PROJECT_ROOT / ".env")
    host = os.environ.get("DB_HOST", "").strip().lower()
    database = os.environ.get("DB_NAME", "").strip()
    user = os.environ.get("DB_USER", "")
    password = os.environ.get("DB_PASSWORD", "")

    if host not in LOCAL_DATABASE_HOSTS:
        raise RuntimeError("Refusing database connection: DB_HOST must be loopback.")
    if database != TARGET_DATABASE:
        raise RuntimeError(
            "Refusing database connection: DB_NAME must be labourmitra_fresh_review."
        )
    if not user or not password:
        raise RuntimeError("Set DB_USER and DB_PASSWORD in the ignored local .env file.")
    if os.environ.get("APP_ENV", "development").strip().lower() == "production":
        raise RuntimeError("Refusing to bootstrap an admin when APP_ENV=production.")
    if os.environ.get("FLASK_ENV", "development").strip().lower() != "development":
        raise RuntimeError("Refusing to bootstrap unless FLASK_ENV=development.")

    try:
        port = int(os.environ.get("DB_PORT", "3306"))
    except ValueError as exc:
        raise RuntimeError("DB_PORT must be a valid TCP port number.") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("DB_PORT must be a valid TCP port number.")

    return {
        "host": host,
        "user": user,
        "password": password,
        "database": TARGET_DATABASE,
        "port": port,
        "connect_timeout": 5,
        "charset": "utf8mb4",
        "autocommit": False,
    }


def _prompt_admin_details():
    name = input("Admin name: ").strip()
    email = input("Admin email: ").strip().lower()
    password = getpass.getpass("Admin password (input hidden): ")
    password_confirmation = getpass.getpass("Confirm admin password: ")

    if not name or len(name) > 100:
        raise ValueError("Admin name must contain 1 to 100 characters.")
    if len(email) > 100 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Enter a valid admin email address (up to 100 characters).")
    if len(password) < 12:
        raise ValueError("Choose an admin password with at least 12 characters.")
    if len(password) > 1024:
        raise ValueError("Admin password is too long.")
    if password != password_confirmation:
        raise ValueError("The password entries did not match.")

    return name, email, password


def _create_first_admin(connection, name, email, password_hash):
    cursor = connection.cursor()
    lock_acquired = False
    try:
        cursor.execute("SELECT GET_LOCK(%s, 10)", (ADMIN_LOCK_NAME,))
        lock_acquired = cursor.fetchone()[0] == 1
        if not lock_acquired:
            raise RuntimeError("Another admin bootstrap is already running.")

        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema=%s AND table_name='users'",
            (TARGET_DATABASE,),
        )
        if cursor.fetchone()[0] != 1:
            raise RuntimeError("The users table is missing; initialize the fresh schema first.")

        cursor.execute("SHOW COLUMNS FROM users")
        user_columns = {row[0] for row in cursor.fetchall()}
        required_columns = {
            "name", "email", "mobile", "password", "role", "verification_status"
        }
        missing_columns = required_columns - user_columns
        if missing_columns:
            raise RuntimeError(
                "The users table is missing required admin columns: "
                + ", ".join(sorted(missing_columns))
                + ". Review the schema migration order before bootstrapping."
            )

        cursor.execute("SELECT COUNT(*) FROM users WHERE role='admin'")
        if cursor.fetchone()[0]:
            raise RuntimeError("An admin account already exists; bootstrap is one-time only.")

        cursor.execute("SELECT 1 FROM users WHERE email=%s LIMIT 1", (email,))
        if cursor.fetchone():
            raise RuntimeError("That email is already assigned to an account.")

        cursor.execute(
            "SELECT 1 FROM users WHERE mobile=%s LIMIT 1",
            (ADMIN_MOBILE_SENTINEL,),
        )
        if cursor.fetchone():
            raise RuntimeError(
                "The schema's reserved admin mobile value is already in use; "
                "resolve it before bootstrapping."
            )

        cursor.execute(
            "INSERT INTO users "
            "(name, email, mobile, password, role, verification_status) "
            "VALUES (%s, %s, %s, %s, 'admin', 'verified')",
            (name, email, ADMIN_MOBILE_SENTINEL, password_hash),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("Admin account was not inserted.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        if lock_acquired:
            cursor.execute("SELECT RELEASE_LOCK(%s)", (ADMIN_LOCK_NAME,))
            cursor.fetchone()
        cursor.close()


def main():
    try:
        db_config = _local_database_config()
        print("Target confirmed: labourmitra_fresh_review on a loopback MySQL host.")
        if input("Create the first admin account now? [y/N]: ").strip().lower() != "y":
            print("Cancelled; no database connection was made.")
            return 0

        name, email, password = _prompt_admin_details()
        password_hash = generate_password_hash(password)
        del password

        connection = pymysql.connect(**db_config)
        try:
            _create_first_admin(connection, name, email, password_hash)
        finally:
            connection.close()
        print("First admin account created. Sign in using the email entered above.")
        return 0
    except (RuntimeError, ValueError) as exc:
        print(f"Admin bootstrap stopped: {exc}")
        return 1
    except pymysql.MySQLError:
        print(
            "Admin bootstrap failed during local database access; "
            "details are suppressed to protect credentials."
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
