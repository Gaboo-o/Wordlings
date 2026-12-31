"""Add community access policies and controlled submission and review."""

from pathlib import Path

from alembic import op

revision = "0003_community"
down_revision = "0002_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        (Path(__file__).parents[1] / "sql" / "0003_community.sql").read_text(
            encoding="utf-8"
        )
    )


def downgrade():
    op.execute("""
      DO $$
      BEGIN
        IF EXISTS (SELECT FROM pg_roles WHERE rolname='wordlings_member') THEN
          REVOKE SELECT,INSERT,DELETE ON usage_marks,votes,bookmarks FROM wordlings_member;
        END IF;
      END $$;
      DROP FUNCTION submit_meaning(text,text,text,text,text), decide_meaning(uuid,text,text);
      DROP VIEW my_submissions,reviewable;
      DROP POLICY own_usage ON usage_marks;
      DROP POLICY own_votes ON votes;
      ALTER TABLE usage_marks DISABLE ROW LEVEL SECURITY;
      ALTER TABLE votes DISABLE ROW LEVEL SECURITY;
      ALTER FUNCTION require_public_definition() SECURITY INVOKER;
      ALTER FUNCTION require_public_definition() RESET search_path;
      GRANT EXECUTE ON FUNCTION require_public_definition() TO PUBLIC;
    """)
