
# Quick connectivity check for the configured MySQL database.
import os

from sqlalchemy import create_engine, text

from config import Config


def main():
    uri = Config.SQLALCHEMY_DATABASE_URI
    # Avoid printing secrets.
    safe = uri.set(password="***") if getattr(uri, "password", None) else uri
    print(f"Connecting to: {safe}")
    engine = create_engine(uri, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        print("SUCCESS: Python connected to MySQL!")
    except Exception as error:
        print("MYSQL CONNECTION FAILED")
        print(error)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
