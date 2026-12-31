"""Create dictionary tables, policies, constraints and public views."""

from pathlib import Path

from alembic import op

revision = "0001_dictionary"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Immutable SQL lives with this revision. Alembic controls its transaction.
    script = Path(__file__).parents[1] / "sql" / "0001_dictionary.sql"
    op.execute(script.read_text(encoding="utf-8"))


def downgrade():
    # Extensions and login roles are shared infrastructure. Keep them installed.
    op.execute("""
        DROP VIEW searchable_embeddings, public_dictionary, review_queue;
        DROP VIEW approved_text;
        DROP TABLE private_stories, bookmarks, votes, usage_marks,
                   definition_embeddings, examples;
        DROP TABLE definitions, terms, users;
        DROP FUNCTION clear_removed_embedding(), require_story_target(),
                      require_public_definition();
    """)
