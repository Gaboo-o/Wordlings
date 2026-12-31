"""Enable revocable sessions and scoped access to account data."""

from alembic import op

revision = "0002_accounts"
down_revision = "0001_dictionary"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE web_sessions (
            token_hash text PRIMARY KEY CHECK(length(token_hash)=64),
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at timestamptz NOT NULL
        );
        CREATE INDEX sessions_by_user ON web_sessions(user_id);
        CREATE INDEX sessions_by_expiry ON web_sessions(expires_at);

        CREATE TABLE auth_limits (
            client_key text PRIMARY KEY,
            window_start timestamptz NOT NULL,
            attempts integer NOT NULL CHECK (attempts > 0)
        );
        CREATE INDEX limits_by_time ON auth_limits(window_start);
        CREATE INDEX stories_recent ON private_stories(user_id, updated_at DESC, definition_id DESC);

        -- Only a single named account can be looked up at a time.
        CREATE FUNCTION login_candidate(name text)
          RETURNS TABLE(id uuid, username text, role text, password_hash text)
          LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT u.id, u.username, u.role, u.password_hash
          FROM public.users u WHERE lower(u.username)=lower(name)
            AND u.password_hash <> '!disabled'
        $$;
        REVOKE ALL ON FUNCTION login_candidate(text) FROM PUBLIC;

        -- The existing trigger locks a definition during the write. The service
        -- itself needs neither raw definition access nor UPDATE on definitions.
        ALTER FUNCTION require_story_target() SET search_path = pg_catalog, public, pg_temp;
        ALTER FUNCTION require_story_target() SECURITY DEFINER;
        REVOKE ALL ON FUNCTION require_story_target() FROM PUBLIC;
    """)


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname='wordlings_member') THEN
                REVOKE SELECT, INSERT, UPDATE(story,updated_at), DELETE
                    ON private_stories FROM wordlings_member;
                REVOKE SELECT(id,username,role), INSERT(username,password_hash)
                    ON users FROM wordlings_member;
                REVOKE SELECT ON public_dictionary FROM wordlings_member;
            END IF;
        END $$;
        ALTER FUNCTION require_story_target() SECURITY INVOKER;
        ALTER FUNCTION require_story_target() RESET search_path;
        GRANT EXECUTE ON FUNCTION require_story_target() TO PUBLIC;
        DROP FUNCTION login_candidate(text);
        DROP INDEX stories_recent;
        DROP TABLE web_sessions, auth_limits;
    """)
