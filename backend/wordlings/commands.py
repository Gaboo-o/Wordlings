import json
import os
from pathlib import Path

import click
from flask import current_app
from flask.cli import with_appcontext
from psycopg import sql
from sqlalchemy import text

from . import db


@click.command("export-openapi")
@click.argument("destination", type=click.Path(path_type=Path))
@with_appcontext
def export_contract(destination):
    """Export the real registered API schema without touching the database."""
    with current_app.test_client() as client:
        response = client.get("/api/openapi.json")
        if response.status_code != 200:
            raise click.ClickException("Could not export the API contract.")
        destination.write_text(
            json.dumps(response.get_json(), indent=2, sort_keys=True) + "\n"
        )


def _provision_login(cur, name, password):
    cur.execute(
        "SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls OR rolinherit OR rolreplication FROM pg_roles WHERE rolname = %s",
        (name,),
    )
    existing = cur.fetchone()
    if existing and current_app.config.get("REUSE_SERVICE_LOGINS"):
        # Managed Postgres owners cannot ALTER privileged role flags on a retry.
        # Reapply grants only. The setup tool checks each password with a real login.
        if existing[0]:
            raise click.ClickException("Refusing to reuse a privileged role.")
        return
    verb = sql.SQL("ALTER") if existing else sql.SQL("CREATE")
    cur.execute(
        sql.SQL(
            "{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOINHERIT NOBYPASSRLS PASSWORD {}"
        ).format(verb, sql.Identifier(name), sql.Literal(password))
    )


@click.command("grant-reader")
@with_appcontext
def grant_reader():
    """Provision the dedicated local runtime role using the migration connection."""
    password = os.getenv("READER_PASSWORD")
    if not password:
        raise click.ClickException("Provide READER_PASSWORD.")
    with db.engine.begin() as conn, conn.connection.driver_connection.cursor() as cur:
        _provision_login(cur, "wordlings_reader", password)
        cur.execute("GRANT USAGE ON SCHEMA public TO wordlings_reader")
        cur.execute(
            "GRANT SELECT ON public_dictionary,searchable_embeddings TO wordlings_reader"
        )
    click.echo("Granted public_dictionary access to wordlings_reader.")


@click.command("seed-demo")
@with_appcontext
def seed():
    """Insert the fictional starter dictionary. Existing entries are preserved."""
    from .fixtures import insert_demo

    with db.engine.begin() as conn:
        insert_demo(conn)
    click.echo("Demo dictionary ready.")


@click.command("grant-member")
@with_appcontext
def grant_member():
    """Provision the account connection. Never grant it to the public reader."""
    password = os.getenv("MEMBER_PASSWORD")
    if not password:
        raise click.ClickException("Provide MEMBER_PASSWORD.")
    with db.engine.begin() as conn, conn.connection.driver_connection.cursor() as cur:
        _provision_login(cur, "wordlings_member", password)
        cur.execute("""
            GRANT USAGE ON SCHEMA public TO wordlings_member;
            GRANT SELECT ON public_dictionary TO wordlings_member;
            GRANT SELECT (id,username,role), INSERT (username,password_hash) ON users TO wordlings_member;
            GRANT EXECUTE ON FUNCTION login_candidate(text) TO wordlings_member;
            GRANT SELECT,INSERT,DELETE ON web_sessions TO wordlings_member;
            GRANT SELECT,INSERT,UPDATE,DELETE ON auth_limits TO wordlings_member;
            GRANT SELECT,INSERT,UPDATE(story,updated_at),DELETE ON private_stories TO wordlings_member;
            GRANT SELECT,INSERT,DELETE ON usage_marks,votes,bookmarks TO wordlings_member;
            GRANT SELECT ON my_submissions,reviewable TO wordlings_member;
            GRANT EXECUTE ON FUNCTION submit_meaning(text,text,text,text,text) TO wordlings_member;
            GRANT EXECUTE ON FUNCTION decide_meaning(uuid,text,text) TO wordlings_member;
        """)
    click.echo("Provisioned wordlings_member.")


@click.command("set-moderator")
@click.argument("username")
@click.option("--remove", is_flag=True, help="Return the account to member status.")
@with_appcontext
def set_moderator(username, remove):
    """Assign a reviewer from the migration console. No public role endpoint."""
    role = "member" if remove else "moderator"
    with db.engine.begin() as conn:
        name = conn.scalar(
            text("""UPDATE users SET role=:role
            WHERE lower(username)=lower(:username) AND password_hash<>'!disabled'
            RETURNING username"""),
            {"username": username, "role": role},
        )
        if not name:
            raise click.ClickException("Register this username in Wordlings first.")
    click.echo(f"{name} is now a {role}.")


@click.command("grant-indexer")
@with_appcontext
def grant_indexer():
    """Provision an indexer that has no permission to read users or private stories."""
    password = os.getenv("INDEXER_PASSWORD")
    if not password:
        raise click.ClickException("Provide INDEXER_PASSWORD.")
    with db.engine.begin() as conn, conn.connection.driver_connection.cursor() as cur:
        _provision_login(cur, "wordlings_indexer", password)
        cur.execute("""
            GRANT USAGE ON SCHEMA public TO wordlings_indexer;
            GRANT SELECT ON embedding_inputs,searchable_embeddings TO wordlings_indexer;
            GRANT EXECUTE ON FUNCTION store_embedding(uuid,text,text,vector) TO wordlings_indexer;
        """)
    click.echo("Provisioned wordlings_indexer.")
