"""Local setup tool. Neither the owner connection nor user data is copied to Render."""

import argparse
import getpass
import os
import re
import secrets
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool

from . import create_app

ROLES = {
    "DATABASE_URL": "reader",
    "MEMBER_DATABASE_URL": "member",
    "INDEXER_DATABASE_URL": "indexer",
}


class SetupError(Exception):
    pass


def connection_hint(exc):
    """Return only fixed messages. Driver errors can include secret connection data."""
    reason = str(exc.orig).lower()
    hints = (
        (
            (
                "could not translate",
                "name resolution",
                "getaddrinfo",
                "name or service not known",
            ),
            "DNS failed. Check the direct Neon hostname and Docker DNS.",
        ),
        (
            (
                "certificate verify failed",
                "root certificate",
                "certificate validation",
                "does not match host",
                "trusted root",
            ),
            "TLS certificate verification failed. Check the container CA bundle, system clock and network proxy. Keep verify-full enabled.",
        ),
        (
            (
                "password authentication failed",
                "authentication failed",
                "no password supplied",
                "role does not exist",
            ),
            "Authentication failed. For the owner, copy a fresh direct URI from Neon Connect. For service logins, keep the original render.env.",
        ),
        (
            ("channel binding", "channel_binding"),
            "Channel binding failed. Check the direct Neon endpoint and any TLS proxy.",
        ),
        (
            ("not allowed to connect", "ip address is not allowed", "ip allow"),
            "Access denied. Check the Neon project's network restrictions.",
        ),
        (
            (
                "endpoint is disabled",
                "endpoint not found",
                "compute time quota",
                "quota exceeded",
            ),
            "Check the selected project's endpoint status and usage in Neon.",
        ),
        (
            (
                "timeout",
                "timed out",
                "connection refused",
                "network is unreachable",
                "no route to host",
            ),
            "Connection unreachable. Check Neon status and outbound TCP 5432 from Docker, then retry.",
        ),
    )
    for patterns, hint in hints:
        if any(pattern in reason for pattern in patterns):
            return hint
    return "Unclassified database connection error. Check the Neon project status and try the read-only check."


def check_connection(owner):
    """Exercise the same TLS and authentication options without changing the database."""
    engine = create_engine(owner, poolclass=NullPool, hide_parameters=True)
    with engine.connect() as conn:
        if conn.scalar(text("SELECT 1")) != 1:
            raise SetupError("Unexpected database response.")
    print("OK Neon owner connection. No database changes made.")


def neon_owner(raw):
    try:
        url = make_url(raw.strip())
        if (
            url.drivername not in ("postgres", "postgresql", "postgresql+psycopg")
            or not re.fullmatch(
                r"ep-[a-z0-9-]+(?:\.[a-z0-9-]+)+\.neon\.tech", url.host or ""
            )
            or "-pooler." in url.host
            or url.port not in (None, 5432)
            or not url.username
            or not url.password
            or not url.database
            or url.username.startswith("wordlings_")
        ):
            raise ValueError()
        # Discard URL overrides, including alternate hosts, and enforce TLS validation.
        return url.set(
            drivername="postgresql+psycopg",
            query={
                "sslmode": "verify-full",
                "sslrootcert": "system",
                "channel_binding": "require",
            },
        )
    except Exception:
        raise SetupError(
            "Paste the Neon owner's direct postgresql:// URL. Turn Connection pooling off."
        ) from None


def login_urls(owner, path):
    if path.exists():
        if path.is_symlink() or path.stat().st_mode & 0o077:
            raise SetupError(
                "The existing settings file must be private (chmod 600) and not a symlink."
            )
        pairs = dict(
            line.split("=", 1) for line in path.read_text().splitlines() if line
        )
        if set(pairs) != set(ROLES):
            raise SetupError(
                "Unexpected saved settings. Check ~/.config/wordlings/render.env."
            )
        urls = {k: make_url(val) for k, val in pairs.items()}
        for name, role in ROLES.items():
            url = urls[name]
            if not url.password or url != owner.set(
                username="wordlings_" + role, password=url.password
            ):
                raise SetupError(
                    "Different Neon endpoint or role. Keep the original file and use the original endpoint."
                )
        return urls
    urls = {
        k: owner.set(username="wordlings_" + role, password=secrets.token_urlsafe(32))
        for k, role in ROLES.items()
    }
    # Write before creating roles, so a retry always reuses the same credentials.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        for key, url in urls.items():
            f.write(f"{key}={url.render_as_string(hide_password=False)}\n")
    return urls


def provision(owner, path, moderator=None):
    app = create_app(
        {
            "SQLALCHEMY_DATABASE_URI": owner,
            "MEMBER_DATABASE_URL": None,
            "REUSE_SERVICE_LOGINS": True,
            "HOSTED": False,
            "AI_PROVIDER": "off",
            "TESTING": False,
        }
    )
    runner = app.test_cli_runner()

    def execute(*args):
        result = runner.invoke(args=list(args))
        if result.exit_code:
            raise SetupError(
                "Failed at "
                + " ".join(args[:2])
                + ". Check the Neon owner, database and permissions. No credentials were printed."
            )
        print("OK", *args[:2])

    if moderator:
        if not path.exists():
            raise SetupError("Run setup first. The private settings file is missing.")
        login_urls(owner, path)
        execute("set-moderator", moderator)
        return
    from . import db

    with app.app_context(), db.engine.connect() as conn:
        # Never adopt an unrelated database or silently change existing role passwords.
        known = conn.scalar(
            text(
                "SELECT to_regclass('public.alembic_version') IS NOT NULL AND to_regclass('public.definitions') IS NOT NULL"
            )
        )
        existing = conn.scalar(
            text("SELECT count(*) FROM pg_tables WHERE schemaname='public'")
        )
        role_exists = conn.scalar(
            text(
                "SELECT EXISTS(SELECT FROM pg_roles WHERE rolname IN ('wordlings_reader','wordlings_member','wordlings_indexer'))"
            )
        )
        if (existing and not known) or (not path.exists() and role_exists):
            raise SetupError(
                "Use a new, empty Neon project or restore the matching private render.env file first."
            )
    urls = login_urls(owner, path)
    execute("db", "upgrade")
    execute("seed-demo")
    for name, role in ROLES.items():
        os.environ[role.upper() + "_PASSWORD"] = urls[name].password
        execute("grant-" + role)
    checks = {
        "reader": "SELECT count(*) FROM public_dictionary",
        "member": "SELECT count(*) FROM my_submissions",
        "indexer": "SELECT count(*) FROM embedding_inputs",
    }
    for name, role in ROLES.items():
        engine = create_engine(urls[name], poolclass=NullPool)
        with engine.connect() as conn:
            if conn.scalar(
                text(
                    "SELECT rolsuper OR rolcreaterole OR rolbypassrls FROM pg_roles WHERE rolname=current_user"
                )
            ):
                raise SetupError(
                    "Unsafe role. Use a dedicated project with roles created by this command."
                )
            count = conn.scalar(text(checks[role]))
            if role == "reader":
                print(f"Public meanings: {count}")
    print(
        "Verified all three logins. Open ~/.config/wordlings/render.env privately to enter the Render settings."
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["setup", "check", "moderator"], default="setup", nargs="?"
    )
    parser.add_argument("username", nargs="?")
    args = parser.parse_args()
    if (args.action == "moderator") != bool(args.username):
        parser.error("Only the moderator command takes a username.")
    if not sys.stdin.isatty():
        parser.error("Use an interactive terminal.")
    try:
        owner = neon_owner(
            getpass.getpass("Paste Neon direct owner URL (hidden), then press Enter: ")
        )
        print(f"Target: {owner.host} / {owner.database}")
        if input("Type yes to proceed: ").strip() != "yes":
            raise SetupError("Cancelled without changes.")
        if args.action == "check":
            check_connection(owner)
            return
        provision(owner, Path("/settings/render.env"), args.username)
    except SetupError as exc:
        sys.exit(str(exc))
    except OperationalError as exc:
        sys.exit("Neon connection failed. " + connection_hint(exc))
    except Exception as exc:
        # Database exceptions can include the URI or SQL parameters.
        sys.exit(
            f"Setup stopped ({type(exc).__name__}). Check connectivity, credentials and file permissions. Keep any generated render.env for retry."
        )


if __name__ == "__main__":
    main()
