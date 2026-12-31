"""Application factory for the Wordlings API and optional built React app."""

import os
import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_migrate import Migrate
from flask_smorest import Api
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

db = SQLAlchemy()
migrate = Migrate()


def create_app(config=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL"),
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
        HOSTED=os.getenv("WORDLINGS_HOSTED") == "1",
        INDEXER_DATABASE_URL=os.getenv("INDEXER_DATABASE_URL"),
        MEMBER_DATABASE_URL=os.getenv("MEMBER_DATABASE_URL"),
        SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_NAME="wordlings",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "1") != "0",
        SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        WTF_CSRF_TIME_LIMIT=43200,
        MAX_CONTENT_LENGTH=32768,
        AUTH_ATTEMPTS_PER_MINUTE=30,
        API_TITLE="Wordlings",
        API_VERSION="0.5.0",
        AI_PROVIDER=os.getenv("AI_PROVIDER", "off"),
        MODEL_DIR=os.getenv("MODEL_DIR", "/models"),
        CLOUDFLARE_ACCOUNT_ID=os.getenv("CLOUDFLARE_ACCOUNT_ID", ""),
        CLOUDFLARE_API_TOKEN=os.getenv("CLOUDFLARE_API_TOKEN", ""),
        MEANING_PER_MINUTE=12,
        OPENAPI_VERSION="3.0.3",
        OPENAPI_URL_PREFIX="/api",
        OPENAPI_JSON_PATH="openapi.json",
        WEB_DIST=os.getenv(
            "WEB_DIST", str(Path(app.root_path).parents[1] / "frontend" / "dist")
        ),
    )
    if config:
        app.config.update(config)
    if not app.config["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError(
            "Set DATABASE_URL to a PostgreSQL URL using postgresql+psycopg://"
        )
    if app.config["HOSTED"]:
        from .hosting import configure_hosted

        configure_hosted(app)
    db.init_app(app)
    migrate.init_app(app, db)
    api = Api(app)

    from .accounts import auth, configure
    from .benchmark import benchmark_search
    from .commands import (
        export_contract,
        grant_indexer,
        grant_member,
        grant_reader,
        seed,
        set_moderator,
    )
    from .community import community
    from .indexing import index_meanings
    from .routes import public
    from .semantic import semantic
    from .stories import stories

    configure(app)
    api.register_blueprint(semantic)
    api.register_blueprint(public)
    api.register_blueprint(auth)
    api.register_blueprint(stories)
    api.register_blueprint(community)
    for cmd in (
        export_contract,
        seed,
        grant_reader,
        grant_member,
        set_moderator,
        grant_indexer,
        index_meanings,
        benchmark_search,
    ):
        app.cli.add_command(cmd)

    @app.errorhandler(SQLAlchemyError)
    def db_error(error):
        db.session.rollback()
        app.logger.error("Database request failed (%s)", type(error).__name__)
        return jsonify(message="The dictionary is temporarily unavailable."), 503

    @app.errorhandler(HTTPException)
    def http_error(error):
        info = getattr(error, "data", {}) or {}
        return jsonify(
            message=info.get("message", error.name), code=error.code
        ), error.code

    # Explicit SPA routes keep missing API paths and missing assets as real 404s.
    @app.get("/")
    @app.get("/search")
    @app.get("/meaning/<uuid:meaning_id>")
    def index(meaning_id=None):
        if meaning_id is not None:
            from .queries import one

            if one(meaning_id) is None:
                preferred = request.accept_mimetypes.best_match(
                    ["text/html", "application/json"]
                )
                if preferred == "text/html":
                    # Keep a genuine HTTP 404 and let React render a way back home.
                    response = send_from_directory(
                        app.config["WEB_DIST"], "index.html", conditional=False
                    )
                else:
                    response = jsonify(message="Meaning not found.")
                response.vary.add("Accept")
                return response, 404
        return send_from_directory(app.config["WEB_DIST"], "index.html")

    @app.get("/<any(assets,art,fonts):folder>/<path:filename>")
    def assets(folder, filename):
        return send_from_directory(Path(app.config["WEB_DIST"]) / folder, filename)

    @app.get("/livez")
    def liveness():
        # Render polls this frequently. Keep Neon free to scale to zero.
        return jsonify(status="ok")

    if app.config["HOSTED"]:
        from .hosting import sync_index

        with app.app_context():
            sync_index()

    return app
