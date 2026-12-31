from flask.views import MethodView
from flask_smorest import Blueprint, abort
from marshmallow import Schema, ValidationError, fields, validate, validates
from sqlalchemy import text

from . import db, queries

public = Blueprint(
    "dictionary", __name__, url_prefix="/api", description="Public phrase lookup"
)


class Search(Schema):
    q = fields.String(load_default="", validate=validate.Length(max=200))
    limit = fields.Integer(load_default=24, validate=validate.Range(min=1, max=50))
    cursor = fields.UUID(load_default=None, allow_none=True)

    @validates("q")
    def check_query(self, value, **kwargs):
        if "\x00" in value or (value.strip() and not queries.normalize(value)):
            raise ValidationError("Enter a word or phrase.")


class Label(Schema):
    definition_id = fields.UUID(required=True)
    display_text = fields.String(required=True)


class Meaning(Label):
    term_id = fields.UUID(required=True)
    language_tag = fields.String(required=True)
    body = fields.String(required=True)
    contributor = fields.String(required=True)
    examples = fields.List(fields.String(), required=True)
    usage_count = fields.Integer(required=True)
    helpful_count = fields.Integer(required=True)
    similarity = fields.Float()


class Page(Schema):
    items = fields.List(fields.Nested(Meaning), required=True)
    next_cursor = fields.UUID(allow_none=True, required=True)


class Health(Schema):
    status = fields.String(required=True)


@public.route("/health")
class HealthCheck(MethodView):
    @public.response(200, Health)
    def get(self):
        """Check that the public view is available to this login."""
        db.session.execute(text("SELECT 1 FROM public_dictionary LIMIT 1"))
        return {"status": "ok"}


@public.route("/discover")
class Discover(MethodView):
    @public.response(200, Label(many=True))
    def get(self):
        """Get compact labels for clickable meteors."""
        return queries.discover()


@public.route("/terms")
class Lookup(MethodView):
    @public.arguments(Search, location="query")
    @public.response(200, Page)
    def get(self, args):
        """Search approved meanings or browse in spelling order."""
        return queries.search(args["q"], args["limit"], args["cursor"])


@public.route("/terms/<uuid:term_id>")
class Term(MethodView):
    @public.response(200, Meaning(many=True))
    @public.alt_response(404)
    def get(self, term_id):
        """List every published meaning of a term."""
        return queries.meanings(term_id) or abort(404, message="Term not found.")


@public.route("/definitions/<uuid:definition_id>")
class Definition(MethodView):
    @public.response(200, Meaning)
    @public.alt_response(404)
    def get(self, definition_id):
        """Resolve one public meaning, including its example sentences."""
        return queries.one(definition_id) or abort(404, message="Meaning not found.")


@public.route("/definitions/<uuid:definition_id>/related")
class Related(MethodView):
    @public.response(200, Meaning(many=True))
    @public.alt_response(404)
    def get(self, definition_id):
        """Find approved neighbors by cached meaning or shared vocabulary."""
        if queries.one(definition_id) is None:
            abort(404, message="Meaning not found.")
        from .semantic import neighbors

        return neighbors(definition_id)
