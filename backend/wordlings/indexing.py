"""The indexer uses its own login. Its inputs contain only published wording."""

import json
import time

import click
from flask.cli import with_appcontext
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import db
from . import embeddings as ai


def index_batch(*, engine=None, ident=None):
    engine = engine if engine is not None else db.engine
    mode = ai.provider()
    if mode == "off":
        raise ai.Unavailable("off")
    model = ai.MODELS[mode]
    # One indexer per dictionary. A transaction never spans a model call.
    with engine.connect() as conn:
        rows = (
            conn.execute(
                text("""
           SELECT p.definition_id,p.content,p.fingerprint FROM embedding_inputs p
           WHERE (CAST(:target AS uuid) IS NULL OR p.definition_id=CAST(:target AS uuid))
             AND NOT EXISTS (SELECT FROM searchable_embeddings s
             WHERE s.definition_id=p.definition_id AND s.model=:model)
           ORDER BY p.definition_id LIMIT 8
        """),
                {"model": model, "target": ident},
            )
            .mappings()
            .all()
        )
    if not rows:
        return 0, 0
    vectors = ai.embed([row["content"] for row in rows])
    with engine.begin() as conn:
        stored = sum(
            bool(
                conn.scalar(
                    text("SELECT store_embedding(:id,:model,:hash,CAST(:v AS vector))"),
                    {
                        "id": row["definition_id"],
                        "model": model,
                        "hash": row["fingerprint"],
                        "v": json.dumps(vector),
                    },
                )
            )
            for row, vector in zip(rows, vectors, strict=True)
        )
    return len(rows), stored


@click.command("index-meanings")
@click.option("--watch", is_flag=True, help="Poll for new approvals and edits.")
@with_appcontext
def index_meanings(watch):
    """Index up to 80 public meanings per pass. Repeated passes skip current rows."""
    if ai.provider() == "off":
        click.echo("Meaning search disabled or credentials missing. Skipping indexing.")
        return
    delay = 60
    while True:
        stored = 0
        try:
            for _ in range(10):
                size, written = index_batch()
                stored += written
                if size < 8 or written < size:
                    break
            if stored or not watch:
                click.echo(f"Indexed {stored} public meanings ({ai.provider()}).")
            delay = 60
        except (ai.Unavailable, SQLAlchemyError) as exc:
            reason = str(exc) if isinstance(exc, ai.Unavailable) else "database"
            if not watch:
                raise click.ClickException(f"Indexing paused ({reason}).") from None
            delay = min(3600, delay * 2)
            click.echo(f"Indexing paused ({reason}). Retrying in {delay}s.")
        if not watch:
            return
        time.sleep(delay)
