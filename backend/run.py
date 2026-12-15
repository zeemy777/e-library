import os
import subprocess
import sys
import threading

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from pathlib import Path
from sqlalchemy import text

from config import Config
from extensions import db

from auth import auth_bp
from library import library_bp
from contact import contact_bp
from admin import admin_bp
from favorites import favorites_bp
from loans import loans_bp
from reviews import reviews_bp


_seed_state = {"status": "not-started", "message": ""}


def _run_seed_once(app):
    """Run the idempotent seed in the background and record the outcome."""
    if _seed_state["status"] == "running":
        return
    _seed_state["status"] = "running"
    try:
        env = os.environ.copy()
        env["AUTO_SEED_ON_START"] = "false"
        result = subprocess.run(
            [sys.executable, "seed_library.py"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=21600,
            env=env,
        )
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        # Keep the status small and secret-free.
        tail = "\n".join(output.splitlines()[-20:])
        if result.returncode == 0:
            _seed_state["status"] = "ok"
            _seed_state["message"] = tail[-2000:]
        else:
            _seed_state["status"] = "error"
            _seed_state["message"] = f"exit={result.returncode}\n{tail[-2000:]}"
    except Exception as exc:
        _seed_state["status"] = "error"
        _seed_state["message"] = str(exc)[:2000]


def _maybe_seed_on_start(app):
    """Seed automatically when the catalogue is empty or clearly incomplete."""
    def worker():
        with app.app_context():
            try:
                from models import Resource
                db.create_all()
                count = Resource.query.count()
                # < 1000 means empty or a partial/interrupted hosted seed.
                if count < 1000:
                    _run_seed_once(app)
                else:
                    _seed_state["status"] = "skipped"
                    _seed_state["message"] = f"resources already present ({count})"
            except Exception as exc:
                _seed_state["status"] = "error"
                _seed_state["message"] = f"startup-check: {exc}"[:2000]

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()


def create_app(config_object=Config):

    app = Flask(__name__)

    # Load configuration.
    app.config.from_object(config_object)

    # Session settings. A Vercel frontend on a different domain needs
    # SameSite=None plus Secure cookies so login sessions survive the
    # cross-origin fetch from the deployed site.
    secure_cookies = os.getenv(
        "SESSION_COOKIE_SECURE", "false"
    ).lower() in {"1", "true", "yes"}

    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = os.getenv(
        "SESSION_COOKIE_SAMESITE", "Lax"
    )
    app.config["SESSION_COOKIE_SECURE"] = secure_cookies

    # Allow the local Vite dev server and any explicitly configured Vercel
    # origin. Never use "*" here: credentialed CORS requests require an exact
    # origin, and a wildcard would be rejected by the browser anyway.
    origins = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ]

    # Initialize CORS.
    CORS(
        app,
        resources={
            r"/api/*": {
                "origins": origins
            }
        },
        supports_credentials=True
    )

    # Initialize database.
    db.init_app(app)

    # Register blueprints.
    app.register_blueprint(auth_bp)
    app.register_blueprint(library_bp)
    app.register_blueprint(contact_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(favorites_bp)
    app.register_blueprint(loans_bp)
    app.register_blueprint(reviews_bp)

    # Backend health check.
    @app.route("/api/health", methods=["GET"])
    def health_check():

        return jsonify({
            "status": "success",
            "message": "E-Library backend is running!"
        })

    # Database health check.
    @app.route("/api/db-health", methods=["GET"])
    def database_health():

        try:
            with db.engine.connect() as connection:
                connection.execute(text("SELECT 1"))

            return jsonify({
                "status": "success",
                "message": "MySQL connection successful!"
            })

        except Exception:

            app.logger.exception(
                "Database connection failed"
            )

            return jsonify({
                "status": "error",
                "message": "Could not connect to MySQL."
            }), 500

    # Read-only seed status (no secrets) to help diagnose hosted startup.
    @app.route("/api/seed-status", methods=["GET"])
    def seed_status():
        try:
            from models import Resource, Category, User
            counts = {
                "resources": Resource.query.count(),
                "categories": Category.query.count(),
                "users": User.query.count(),
            }
        except Exception as exc:
            counts = {"error": str(exc)[:300]}
        return jsonify({"status": "success", "seed": dict(_seed_state), "counts": counts})

    # One-time hosted bootstrap: trigger seeding only when the catalogue is empty.
    @app.route("/api/seed-run", methods=["POST"])
    def seed_run():
        try:
            from models import Resource
            if Resource.query.count() > 0:
                return jsonify({
                    "status": "success",
                    "message": "Catalogue already populated.",
                    "seed": dict(_seed_state),
                })
        except Exception as exc:
            return jsonify({"status": "error", "message": str(exc)[:300]}), 500

        if _seed_state["status"] == "running":
            return jsonify({"status": "success", "message": "Seed already running.", "seed": dict(_seed_state)})

        thread = threading.Thread(target=lambda: _run_seed_once(app), daemon=True)
        thread.start()
        return jsonify({"status": "success", "message": "Seed started.", "seed": dict(_seed_state)})

    # Serve the production React build so the whole site runs
    # from this one Flask server (no separate Vite dev server).
    frontend_dist = Config.FRONTEND_DIST

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def frontend_files(path):

        # Unknown API routes should stay JSON, not the SPA shell.
        if path.startswith("api/"):
            return jsonify({
                "status": "error",
                "message": "Not found."
            }), 404

        requested = frontend_dist / path

        if path and requested.is_file():
            return send_from_directory(frontend_dist, path)

        return send_from_directory(frontend_dist, "index.html")

    # Auto-seed on hosted deployments when the DB is empty/partially seeded.
    if os.getenv("AUTO_SEED_ON_START", "true").lower() in {"1", "true", "yes"}:
        _maybe_seed_on_start(app)

    return app


app = create_app()


if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )