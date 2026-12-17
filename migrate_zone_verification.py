import pymysql
from migration_safety import database_config, parse_migration_args


def migrate(db_config):
    connection = pymysql.connect(**db_config)
    try:
        with connection.cursor() as cursor:
            # Add new columns
            alter_queries = [
                "ALTER TABLE users ADD COLUMN aadhaar_front_image VARCHAR(255) DEFAULT NULL;",
                "ALTER TABLE users ADD COLUMN aadhaar_back_image VARCHAR(255) DEFAULT NULL;",
                "ALTER TABLE users ADD COLUMN address_proof_document VARCHAR(255) DEFAULT NULL;",
                "ALTER TABLE users ADD COLUMN area VARCHAR(100) DEFAULT NULL;"
            ]
            
            for query in alter_queries:
                try:
                    cursor.execute(query)
                except pymysql.err.OperationalError as exc:
                    if not exc.args or exc.args[0] != 1060:
                        raise
            
        connection.commit()
        print("Migration for zone and verification completed successfully.")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

def main(argv=None):
    args = parse_migration_args(
        "Add locality and verification document fields",
        argv=argv,
    )
    if args is None:
        return 0
    migrate(database_config(__file__))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
