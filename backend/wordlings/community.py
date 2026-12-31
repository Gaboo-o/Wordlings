"""Submissions, review decisions and independent per-account actions."""

from flask import request
from flask.views import MethodView
from flask_login import current_user
from flask_smorest import Blueprint, abort
from flask_wtf.csrf import generate_csrf
from marshmallow import RAISE, Schema, fields, validate
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .accounts import as_writer
from .queries import normalize, one
from .routes import Label, Meaning, Page
from .stories import Paging

community = Blueprint(
    "community", __name__, url_prefix="/api", description="Community contributions"
)


class Spelling(Schema):
    display_text = fields.String(required=True, validate=validate.Length(min=1, max=90))
    language_tag = fields.String(
        required=True,
        validate=[
            validate.Length(max=35),
            validate.Regexp(r"^[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*\Z"),
        ],
    )


class Submission(Spelling):
    body = fields.String(required=True, validate=validate.Length(min=1, max=500))
    example = fields.String(load_default="", validate=validate.Length(max=400))
    story = fields.String(load_default="", validate=validate.Length(max=1500))


class Receipt(Schema):
    definition_id = fields.UUID(required=True)
    status = fields.String(required=True)


class ReviewItem(Label):
    body = fields.String(required=True)
    language_tag = fields.String(required=True)
    examples = fields.List(fields.String(), required=True)


class Queue(Schema):
    items = fields.List(fields.Nested(ReviewItem), required=True)
    next_cursor = fields.UUID(required=True, allow_none=True)


class Verdict(Schema):
    decision = fields.String(
        required=True, validate=validate.OneOf(["approve", "reject"])
    )
    reason = fields.String(load_default="", validate=validate.Length(max=400))


class Actions(Schema):
    csrf_token = fields.String(required=True, allow_none=True)
    usage = fields.Boolean(required=True)
    vote = fields.Boolean(required=True)
    bookmark = fields.Boolean(required=True)
    usage_count = fields.Integer(required=True)
    helpful_count = fields.Integer(required=True)


def clean(raw):
    value = raw.strip()
    if "\x00" in raw:
        abort(422, message="Remove the invalid character.")
    return value


def spelling(data):
    label = clean(data["display_text"])
    normalized = normalize(label)
    if not normalized or len(normalized) > 512:
        abort(422, message="Enter a word or phrase.")
    return {
        "spelling": normalized,
        "label": label,
        "lang": data["language_tag"].lower(),
    }


@community.route("/definitions/matches")
class Matching(MethodView):
    @community.arguments(Spelling, location="query", unknown=RAISE)
    @community.response(200, Meaning(many=True))
    def get(self, args):
        """Find already published meanings for a spelling before submitting."""
        with as_writer() as conn:
            return (
                conn.execute(
                    text("""
                SELECT * FROM public_dictionary
                WHERE language_tag=:lang AND normalized_text=:spelling
                ORDER BY usage_count DESC, definition_id LIMIT 25
            """),
                    spelling(args),
                )
                .mappings()
                .all()
            )


@community.route("/definitions")
class Submit(MethodView):
    @community.arguments(Submission, unknown=RAISE)
    @community.response(201, Receipt)
    def post(self, args):
        """Submit one pending meaning. Only the signed-in writer can access their story."""
        public = spelling(args)
        body = clean(args["body"])
        note = clean(args["story"])
        if not body:
            abort(422, message="Enter a meaning.")
        public.update(body=body, example=clean(args["example"]) or None)
        with as_writer() as conn:
            ident = conn.scalar(
                text("SELECT submit_meaning(:lang,:spelling,:label,:body,:example)"),
                public,
            )
            if not ident:
                abort(
                    409,
                    message="That meaning is already published or waiting for your review result.",
                )
            if note:
                conn.execute(
                    text("""INSERT INTO private_stories(user_id,definition_id,story)
                    VALUES (:writer,:id,:story)"""),
                    {"writer": current_user.id, "id": ident, "story": note},
                )
        return {"definition_id": ident, "status": "pending"}


def page(rows):
    return {
        "items": rows[:25],
        "next_cursor": rows[24]["definition_id"] if len(rows) > 25 else None,
    }


def require_moderator():
    if not current_user.is_authenticated:
        abort(401, message="Sign in to review submissions.")
    if current_user.role != "moderator":
        abort(403, message="Moderator access required.")


@community.route("/moderation/pending")
class Pending(MethodView):
    @community.arguments(Paging, location="query", unknown=RAISE)
    @community.response(200, Queue)
    def get(self, args):
        """Read proposed public fields, excluding the reviewer's own contributions."""
        require_moderator()
        with as_writer() as conn:
            rows = (
                conn.execute(
                    text("""
               SELECT definition_id,display_text,body,language_tag,examples FROM reviewable
               WHERE CAST(:cursor AS uuid) IS NULL OR definition_id>:cursor
               ORDER BY definition_id LIMIT 26
            """),
                    args,
                )
                .mappings()
                .all()
            )
        return page(rows)


@community.route("/moderation/definitions/<uuid:definition_id>")
class Review(MethodView):
    @community.arguments(Verdict, unknown=RAISE)
    @community.response(200, Receipt)
    def patch(self, verdict, definition_id):
        """Review an outstanding proposal once. A rejection requires feedback."""
        require_moderator()
        approve = verdict["decision"] == "approve"
        reason = clean(verdict["reason"])
        if not approve and not reason:
            abort(422, message="Give the contributor a reason.")
        with as_writer() as conn:
            status = conn.scalar(
                text("SELECT decide_meaning(:id,:verdict,:reason)"),
                {
                    "id": definition_id,
                    "verdict": "approved" if approve else "rejected",
                    "reason": None if approve else reason,
                },
            )
        errors = {
            "missing": (404, "Meaning not found."),
            "forbidden": (403, "Moderator access required."),
            "self": (403, "Another moderator must review your submission."),
            "invalid": (422, "Check the review decision."),
            "duplicate": (
                409,
                "An identical meaning is public. Reject this duplicate with feedback.",
            ),
            "reviewed": (409, "Already reviewed."),
        }
        if status in errors:
            code, message = errors[status]
            abort(code, message=message)
        if status == "approved":
            from .hosting import sync_index

            sync_index(definition_id)
        return {"definition_id": definition_id, "status": status}


def action_state(conn, ident):
    row = (
        conn.execute(
            text("""
        SELECT usage_count,helpful_count,
           EXISTS(SELECT FROM usage_marks WHERE user_id=:viewer AND definition_id=:id) AS usage,
           EXISTS(SELECT FROM votes WHERE user_id=:viewer AND definition_id=:id) AS vote,
           EXISTS(SELECT FROM bookmarks WHERE user_id=:viewer AND definition_id=:id) AS bookmark
        FROM public_dictionary WHERE definition_id=:id
    """),
            {"viewer": current_user.id, "id": ident},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        abort(404, message="Meaning not found.")
    return {**row, "csrf_token": generate_csrf()}


@community.route("/me/definitions/<uuid:definition_id>")
class Activity(MethodView):
    @community.response(200, Actions)
    def get(self, definition_id):
        """Read my own selections and the public totals separately from the public page."""
        if not current_user.is_authenticated:
            row = one(definition_id)
            if row is None:
                abort(404, message="Meaning not found.")
            return {
                "csrf_token": None,
                "usage": False,
                "vote": False,
                "bookmark": False,
                "usage_count": row["usage_count"],
                "helpful_count": row["helpful_count"],
            }
        with as_writer() as conn:
            return action_state(conn, definition_id)


class Mark(MethodView):
    # Each concrete endpoint below supplies a fixed table name.
    table: str

    def change(self, ident, add):
        if request.get_data():
            abort(422, message="This action takes no request body.")
        with as_writer() as conn:
            if not conn.scalar(
                text("SELECT 1 FROM public_dictionary WHERE definition_id=:id"),
                {"id": ident},
            ):
                abort(404, message="Meaning not found.")
            sql = (
                f"INSERT INTO {self.table}(user_id,definition_id) VALUES (:viewer,:id) ON CONFLICT DO NOTHING"
                if add
                else f"DELETE FROM {self.table} WHERE user_id=:viewer AND definition_id=:id"
            )
            try:
                conn.execute(text(sql), {"viewer": current_user.id, "id": ident})
            except IntegrityError as exc:
                if exc.orig.sqlstate in ("23514", "23503"):
                    abort(404, message="Meaning not found.")
                raise
            return action_state(conn, ident)

    @community.response(200, Actions)
    def put(self, definition_id):
        """Set an action. A retry leaves the same account marked once."""
        return self.change(definition_id, True)

    @community.response(200, Actions)
    def delete(self, definition_id):
        """Clear just this action for the signed-in account."""
        return self.change(definition_id, False)


@community.route("/definitions/<uuid:definition_id>/usage")
class Usage(Mark):
    table = "usage_marks"


@community.route("/definitions/<uuid:definition_id>/vote")
class Vote(Mark):
    table = "votes"


@community.route("/definitions/<uuid:definition_id>/bookmark")
class Bookmark(Mark):
    table = "bookmarks"


@community.route("/me/bookmarks")
class Saved(MethodView):
    @community.arguments(Paging, location="query", unknown=RAISE)
    @community.response(200, Page)
    def get(self, args):
        """Read my bookmarks, newest first. Withdrawn definitions stay unavailable."""
        with as_writer() as conn:
            rows = (
                conn.execute(
                    text("""
                SELECT p.* FROM bookmarks b JOIN public_dictionary p USING(definition_id)
                WHERE b.user_id=:writer AND (CAST(:cursor AS uuid) IS NULL OR
                  (b.created_at,b.definition_id)<(SELECT created_at,definition_id FROM bookmarks
                    WHERE definition_id=:cursor AND user_id=:writer))
                ORDER BY b.created_at DESC,b.definition_id DESC LIMIT 26
            """),
                    {"writer": current_user.id, "cursor": args["cursor"]},
                )
                .mappings()
                .all()
            )
        return page(rows)
