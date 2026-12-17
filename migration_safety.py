"""Shared safeguards for standalone database migration utilities."""

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv


LOCAL_DATABASE_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def parse_migration_args(description, *, destructive=False, argv=None):
    """Return parsed apply arguments, or return None for the safe dry run."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="apply this operation to a local MySQL database",
    )
    if destructive:
        parser.add_argument(
            "--confirm-destructive",
            action="store_true",
            help="confirm bulk data changes or potentially lossy schema changes",
        )

    args = parser.parse_args(argv)
    if not args.apply:
        print(
            "Dry run only: "
            + description
            + ". No database connection or changes were made."
        )
        return None
    if destructive and not args.confirm_destructive:
        parser.error(
            "This operation may change or remove existing data; "
            "pass --confirm-destructive after reviewing the target schema."
        )
    return args


def database_config(script_file, *, required=None, cursorclass=None):
    """Load credentials only on apply and reject any non-loopback database."""
    load_dotenv(Path(script_file).resolve().with_name(".env"))
    required = required or ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Missing database configuration: " + ", ".join(missing))

    host = os.environ["DB_HOST"].strip().lower()
    if host not in LOCAL_DATABASE_HOSTS:
        raise RuntimeError("Refusing non-loopback DB_HOST; only local MySQL is allowed.")

    config = {
        "host": host,
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "port": int(os.environ.get("DB_PORT", "3306")),
    }
    if "DB_NAME" in required:
        config["database"] = os.environ["DB_NAME"]
    if cursorclass is not None:
        config["cursorclass"] = cursorclass
    return config
