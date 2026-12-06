
# Import tools for handling environment variables and file paths.
import os
from pathlib import Path

# Load environment variables from our backend/.env file.
from dotenv import load_dotenv

# SQLAlchemy URL builder safely handles special characters
# in database passwords.
from sqlalchemy import URL
from sqlalchemy.engine import make_url


# Locate and load the backend environment file.
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _database_uri():
    """Build the MySQL connection URL.

    Prefer DATABASE_URL / MYSQL_URL when provided (handy for hosted MySQL
    services such as Aiven, Railway, etc.). Fall back to individual DB_*
    variables for local/dev setups.
    """
    raw = (os.getenv("DATABASE_URL") or os.getenv("MYSQL_URL") or "").strip()
    if raw:
        # Hosted providers sometimes hand out mysql://; SQLAlchemy needs the
        # explicit PyMySQL driver for this project.
        if raw.startswith("mysql://"):
            raw = "mysql+pymysql://" + raw[len("mysql://"):]
        url = make_url(raw)
        # Aiven URIs include ssl-mode=REQUIRED, which PyMySQL doesn't accept as a
        # query arg. Strip it; TLS is enabled via DB_SSL / engine connect_args.
        query = dict(url.query)
        ssl_mode = (query.pop("ssl-mode", None) or query.pop("sslmode", None) or "")
        if ssl_mode:
            os.environ.setdefault("DB_SSL", "true")
        if query != dict(url.query):
            url = url.set(query=query)
        return url

    return URL.create(
        drivername="mysql+pymysql",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "e_library"),
    )


def _engine_options():
    options = {"pool_pre_ping": True}
    if os.getenv("DB_SSL", "").lower() in {"1", "true", "yes"}:
        # PyMySQL enables TLS when an ssl dict is passed.
        ssl_args = {}
        ca = (os.getenv("DB_SSL_CA") or "").strip()
        if ca:
            ssl_args["ca"] = ca
        options["connect_args"] = {"ssl": ssl_args}
    return options


class Config:
    # Flask security key for sessions and authentication.
    # The name must match the .env entry exactly on every platform.
    SECRET_KEY = os.getenv("APP_SECRET_KEY")

    # Folder where uploaded book files are stored.
    UPLOAD_FOLDER = str(BASE_DIR / "uploads")

    # Production React build served by Flask (project_root/frontend/dist).
    FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"

    # Configure the MySQL database connection.
    SQLALCHEMY_DATABASE_URI = _database_uri()

    # Disable unnecessary modification tracking.
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Connection pool / TLS options.
    SQLALCHEMY_ENGINE_OPTIONS = _engine_options()
