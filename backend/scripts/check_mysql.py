from app.database import check_database


if __name__ == "__main__":
    database = check_database()
    print(f"MySQL connected. Schema version: {database['schema_version']}")
