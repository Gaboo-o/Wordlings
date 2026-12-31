"""Settings for the Render public demo only. Compose remains independent."""

import ipaddress
import os

from flask import current_app, request
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool
from werkzeug.middleware.proxy_fix import ProxyFix

from . import embeddings as ai


def configure_hosted(app):
    cfg = app.config
    if not cfg["SESSION_COOKIE_SECURE"] or len(os.environ.get("SECRET_KEY", "")) < 32:
        raise RuntimeError(
            "Hosted mode needs secure cookies and a persistent secret of 32 or more characters."
        )
    target = None
    for name, role in [
        ("SQLALCHEMY_DATABASE_URI", "reader"),
        ("MEMBER_DATABASE_URL", "member"),
        ("INDEXER_DATABASE_URL", "indexer"),
    ]:
        url = make_url(cfg.get(name) or "postgresql://")
        if not (
            url.username == "wordlings_" + role
            and url.password
            and url.host
            and url.database
            and url.drivername == "postgresql+psycopg"
            and url.query.get("sslmode") == "verify-full"
        ):
            raise RuntimeError(
                f"Use the restricted, TLS-verified {role} login from the setup tool."
            )
        this = (url.host, url.port, url.database)
        if target and this != target:
            raise RuntimeError("The three service logins must use the same database.")
        target = this
    # Render terminates HTTPS. No trust is placed in arbitrary forwarded host or port.
    app.wsgi_app = ProxyFix(
        app.wsgi_app, x_for=0, x_proto=1, x_host=0, x_port=0, x_prefix=0
    )
    cfg["SQLALCHEMY_ENGINE_OPTIONS"].update(
        hide_parameters=True, pool_size=2, max_overflow=1
    )

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        return response


def client_address():
    # Only the public Render ingress is configured to supply this header.
    if current_app.config["HOSTED"]:
        try:
            return str(
                ipaddress.ip_address(request.headers.get("CF-Connecting-IP", ""))
            )
        except ValueError:
            pass
    return request.remote_addr or "unknown"


def sync_index(ident=None):
    """Bound startup work. The already committed approval survives any AI outage."""
    from .indexing import index_batch

    app = current_app
    if not app.config["HOSTED"] or ai.provider() != "cloudflare":
        return
    engine = create_engine(
        app.config["INDEXER_DATABASE_URL"], poolclass=NullPool, hide_parameters=True
    )
    try:
        for _ in range(1 if ident else 2):
            size, stored = index_batch(engine=engine, ident=ident)
            if size < 8 or stored < size:
                break
    except (ai.Unavailable, SQLAlchemyError):
        app.logger.warning("Index update deferred. Word search remains available.")
    finally:
        engine.dispose()
