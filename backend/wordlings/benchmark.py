"""Repeatable comparison on fictional inputs. No calls to external services by default."""

import json
import statistics
import time
from pathlib import Path

import click
from flask.cli import with_appcontext
from sqlalchemy import text

from . import db, queries, semantic
from . import embeddings as ai
from .fixtures import key


@click.command("benchmark-search")
@click.option(
    "--allow-cloudflare",
    is_flag=True,
    help="Send the fixed public test prompts to Cloudflare.",
)
@with_appcontext
def benchmark_search(allow_cloudflare):
    """Compare retrieval at three and median search latency on demo definitions."""
    mode = ai.provider()
    if mode == "off" or (mode == "cloudflare" and not allow_cloudflare):
        raise click.ClickException("Select local or explicitly allow Cloudflare.")
    samples = json.loads(
        Path(__file__).with_name("descriptions.json").read_text(encoding="utf-8")
    )
    with db.engine.connect() as conn:
        indexed = set(
            conn.scalars(
                text(
                    "SELECT definition_id FROM searchable_embeddings WHERE model=:model"
                ),
                {"model": ai.MODELS[mode]},
            )
        )
    if not all(key(i) in indexed for i in range(1, 17)):
        raise click.ClickException("Seed and index all 16 demo meanings first.")
    click.echo(
        f"{len(samples)} descriptions · {len(indexed)} indexed meanings · {ai.MODELS[mode]}"
    )
    for engine in ["words", "meaning"]:
        hits = first = 0
        calls = 0
        times = []
        for expected, q in samples:
            start = time.perf_counter()
            if engine == "words":
                rows = queries.search(q, 3, None)["items"]
            else:
                try:
                    vector = ai.embed([q])[0]
                except ai.Unavailable as e:
                    raise click.ClickException(f"Benchmark incomplete ({e}).") from None
                calls += 1
                rows = semantic.nearest(vector, mode)
            times.append((time.perf_counter() - start) * 1000)
            first += int(bool(rows) and key(expected) == rows[0]["definition_id"])
            hits += key(expected) in [row["definition_id"] for row in rows[:3]]
            db.session.remove()
        click.echo(
            f"{engine}: top 1 {first}/{len(samples)}, top 3 {hits}/{len(samples)} ({hits / len(samples):.1%}), median {statistics.median(times):.1f} ms, encodings {calls}, external API calls {calls if mode == 'cloudflare' else 0}"
        )
