"""Public meaning search. Descriptions are POST bodies and never saved as URLs."""

import json

from flask import current_app
from flask.views import MethodView
from flask_smorest import Blueprint, abort
from marshmallow import RAISE, Schema, fields, validate
from sqlalchemy import text

from . import db, queries
from . import embeddings as ai
from .accounts import consume_attempt
from .routes import Meaning

semantic = Blueprint(
    "semantic", __name__, url_prefix="/api/search", description="Search by description"
)


class Options(Schema):
    provider = fields.String(
        required=True, validate=validate.OneOf(["local", "cloudflare", "off"])
    )


class Description(Schema):
    provider = fields.String(
        required=True, validate=validate.OneOf(["local", "cloudflare"])
    )
    q = fields.String(required=True, validate=validate.Length(min=1, max=200))


class Matches(Schema):
    items = fields.List(fields.Nested(Meaning), required=True)
    mode = fields.String(required=True, validate=validate.OneOf(["meaning", "words"]))
    reason = fields.String(required=True, allow_none=True)


@semantic.route("/options")
class SearchOptions(MethodView):
    @semantic.response(200, Options)
    def get(self):
        """Disclose the encoder before accepting text. No inference on page load."""
        return {"provider": ai.provider()}


def ready(mode):
    with db.engine.connect() as conn:
        return conn.scalar(
            text("SELECT EXISTS(SELECT FROM searchable_embeddings WHERE model=:model)"),
            {"model": ai.MODELS[mode]},
        )


def nearest(vector, mode):
    # Materialize only the active space before applying cosine distance. Mixing
    # embeddings from different models would be invalid even at equal dimensions.
    return (
        db.session.execute(
            text("""
      WITH space AS MATERIALIZED (
        SELECT definition_id,embedding FROM searchable_embeddings WHERE model=:model
      ), ranked AS (
        SELECT definition_id,1-(embedding <=> CAST(:query AS vector)) AS similarity FROM space
      )
      SELECT p.*,r.similarity FROM ranked r JOIN public_dictionary p USING(definition_id)
      WHERE r.similarity>=:minimum ORDER BY r.similarity DESC,p.definition_id LIMIT 12
    """),
            {
                "model": ai.MODELS[mode],
                "query": json.dumps(vector),
                "minimum": ai.MIN_SCORE[mode],
            },
        )
        .mappings()
        .all()
    )


def neighbors(ident):
    mode = ai.provider()
    if mode == "off":
        return queries.related(ident)
    # NULL source means an unindexed definition. Fall back to vocabulary only
    # for that case. A genuine low-score result should have no satellites.
    rows = (
        db.session.execute(
            text("""
      WITH space AS MATERIALIZED (
         SELECT definition_id,term_id,embedding FROM searchable_embeddings WHERE model=:model
      ), origin AS (SELECT * FROM space WHERE definition_id=:id),
      ranked AS (
        SELECT a.definition_id,a.term_id,1-(a.embedding <=> o.embedding) AS similarity
        FROM space a JOIN origin o ON a.term_id<>o.term_id
      ), distinct_terms AS (
        SELECT DISTINCT ON(term_id) definition_id,similarity FROM ranked
        WHERE similarity>=:minimum ORDER BY term_id,similarity DESC,definition_id
      ), picks AS (
         SELECT p.*,d.similarity FROM distinct_terms d JOIN public_dictionary p USING(definition_id)
         ORDER BY d.similarity DESC,p.definition_id LIMIT 6
      )
      SELECT picks.* FROM origin LEFT JOIN picks ON true ORDER BY similarity DESC,picks.definition_id
    """),
            {"model": ai.MODELS[mode], "id": ident, "minimum": ai.NEIGHBOR_SCORE[mode]},
        )
        .mappings()
        .all()
    )
    if not rows:
        return queries.related(ident)
    return [row for row in rows if row["definition_id"] is not None]


def fallback(query, reason):
    return {
        "mode": "words",
        "reason": reason,
        "items": queries.search(query, 12, None)["items"],
    }


@semantic.route("/meaning")
class ByMeaning(MethodView):
    @semantic.arguments(Description, unknown=RAISE)
    @semantic.response(200, Matches)
    def post(self, args):
        """One submission of up to 200 characters. Failed AI lookups fall back to words."""
        query = args["q"].strip()
        if not queries.normalize(query) or "\x00" in query:
            abort(422, message="Describe a phrase in up to 200 characters.")
        mode = ai.provider()
        if mode == "off" or args["provider"] != mode:
            return fallback(query, "changed")
        if not consume_attempt("meaning", current_app.config["MEANING_PER_MINUTE"]):
            return fallback(query, "limit")
        if not ready(mode):
            return fallback(query, "indexing")
        try:
            vector = ai.embed([query])[0]
        except ai.Unavailable as exc:
            return fallback(query, str(exc))
        return {"mode": "meaning", "reason": None, "items": nearest(vector, mode)}
