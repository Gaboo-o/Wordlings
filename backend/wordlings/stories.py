"""Writer-only reads and edits. The owner never comes from request data."""

from flask.views import MethodView
from flask_login import current_user
from flask_smorest import Blueprint, abort
from marshmallow import RAISE, Schema, fields, validate
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .accounts import as_writer

stories = Blueprint(
    "stories",
    __name__,
    url_prefix="/api/me",
    description="My words and private stories",
)


class Draft(Schema):
    story = fields.String(required=True, validate=validate.Length(min=1, max=1500))


class Story(Schema):
    definition_id = fields.UUID(required=True)
    display_text = fields.String(required=True, allow_none=True)
    body = fields.String(required=True, allow_none=True)
    story = fields.String(required=True, allow_none=True)
    updated_at = fields.DateTime(required=True, allow_none=True)
    status = fields.String(required=True)
    feedback = fields.String(required=True, allow_none=True)


class NotebookEntry(Story):
    submitted = fields.Boolean(required=True)
    used = fields.Boolean(required=True)


class WordPage(Schema):
    items = fields.List(fields.Nested(NotebookEntry), required=True)
    next_cursor = fields.UUID(required=True, allow_none=True)


class Paging(Schema):
    cursor = fields.UUID(load_default=None, allow_none=True)


def read_story(conn, definition_id):
    # A withdrawn meaning is reduced to a neutral label on the client.
    row = (
        conn.execute(
            text("""
        SELECT x.id AS definition_id,coalesce(d.display_text,m.display_text) AS display_text,
           coalesce(d.body,m.body) AS body,s.story,s.updated_at, m.feedback,
           coalesce(m.status,CASE WHEN d.definition_id IS NULL THEN 'archived' ELSE 'approved' END) AS status
        FROM (SELECT CAST(:id AS uuid) AS id) x
        LEFT JOIN public_dictionary d ON d.definition_id=x.id
        LEFT JOIN my_submissions m ON m.definition_id=x.id
        LEFT JOIN private_stories s ON s.definition_id=x.id AND s.user_id=:writer
        WHERE d.definition_id IS NOT NULL OR s.definition_id IS NOT NULL OR m.definition_id IS NOT NULL
    """),
            {"id": definition_id, "writer": current_user.id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        abort(404, message="Meaning not found.")
    return row


@stories.route("/stories/<uuid:definition_id>")
class PrivateStory(MethodView):
    @stories.response(200, Story)
    def get(self, definition_id):
        """Return my own story or a blank page for a published meaning."""
        with as_writer() as conn:
            return read_story(conn, definition_id)

    @stories.arguments(Draft, unknown=RAISE)
    @stories.response(200, Story)
    def put(self, draft, definition_id):
        """Create or revise my story for this meaning."""
        content = draft["story"].strip()
        if not content or "\x00" in content:
            abort(422, message="Enter a story of 1 to 1,500 characters.")
        with as_writer() as conn:
            original = read_story(conn, definition_id)
            params = {"writer": current_user.id, "id": definition_id, "story": content}
            if original["body"] is None:
                conn.execute(
                    text("""
                    UPDATE private_stories SET story=:story, updated_at=now()
                    WHERE user_id=:writer AND definition_id=:id
                """),
                    params,
                )
            else:
                try:
                    conn.execute(
                        text("""
                        INSERT INTO private_stories(user_id,definition_id,story)
                        VALUES (:writer,:id,:story)
                        ON CONFLICT (user_id,definition_id) DO UPDATE
                        SET story=excluded.story,updated_at=now()
                    """),
                        params,
                    )
                except IntegrityError as exc:
                    if exc.orig.sqlstate in ("23514", "23503"):
                        abort(404, message="Meaning not found.")
                    raise
            return read_story(conn, definition_id)

    @stories.response(204)
    def delete(self, definition_id):
        """Delete my copy only."""
        with as_writer() as conn:
            read_story(conn, definition_id)
            conn.execute(
                text("""
                DELETE FROM private_stories WHERE user_id=:writer AND definition_id=:id
            """),
                {"writer": current_user.id, "id": definition_id},
            )


@stories.route("/words")
class Words(MethodView):
    @stories.arguments(Paging, location="query", unknown=RAISE)
    @stories.response(200, WordPage)
    def get(self, args):
        """My submissions, usage marks and stories, newest activity first."""
        with as_writer() as conn:
            rows = (
                conn.execute(
                    text("""
                WITH ids AS (
                    SELECT definition_id FROM my_submissions
                    UNION SELECT definition_id FROM private_stories WHERE user_id=:writer
                    UNION SELECT definition_id FROM usage_marks WHERE user_id=:writer
                ), entries AS (
                    SELECT ids.definition_id, coalesce(d.display_text,m.display_text) AS display_text,
                        coalesce(d.body,m.body) AS body,s.story,s.updated_at,m.feedback,
                        m.definition_id IS NOT NULL AS submitted,u.definition_id IS NOT NULL AS used,
                        coalesce(m.status, CASE WHEN d.definition_id IS NULL THEN 'archived'
                                             ELSE 'approved' END) AS status,
                        greatest(s.updated_at,m.created_at,u.created_at) AS activity
                    FROM ids
                    LEFT JOIN my_submissions m USING(definition_id)
                    LEFT JOIN public_dictionary d USING(definition_id)
                    LEFT JOIN private_stories s ON s.definition_id=ids.definition_id AND s.user_id=:writer
                    LEFT JOIN usage_marks u ON u.definition_id=ids.definition_id AND u.user_id=:writer
                    WHERE d.definition_id IS NOT NULL OR m.definition_id IS NOT NULL OR s.story IS NOT NULL
                )
                SELECT * FROM entries
                WHERE CAST(:cursor AS uuid) IS NULL OR (activity,definition_id) <
                  (SELECT activity,definition_id FROM entries WHERE definition_id=:cursor)
                ORDER BY activity DESC,definition_id DESC LIMIT 26
            """),
                    {"writer": current_user.id, "cursor": args["cursor"]},
                )
                .mappings()
                .all()
            )
            return {
                "items": rows[:25],
                "next_cursor": rows[24]["definition_id"] if len(rows) > 25 else None,
            }
