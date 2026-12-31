CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    username text NOT NULL CHECK (username ~ '^[A-Za-z0-9_]{3,32}$'),
    password_hash text NOT NULL CHECK (length(btrim(password_hash)) > 0),
    role text NOT NULL DEFAULT 'member' CHECK (role IN ('member','moderator')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_username_ci ON users (lower(username));

-- The API normalizes the spelling. Preserve submitted spelling on each meaning.
-- Public routes use the stable term id. A pending submission cannot set the public title.
CREATE TABLE terms (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    language_tag text NOT NULL DEFAULT 'und' CHECK (length(btrim(language_tag)) BETWEEN 2 AND 35),
    normalized_text text NOT NULL CHECK (length(btrim(normalized_text)) BETWEEN 1 AND 512),
    UNIQUE (language_tag, normalized_text)
);
CREATE INDEX terms_spelling_trgm ON terms USING gin (normalized_text gin_trgm_ops);

CREATE TABLE definitions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    term_id uuid NOT NULL REFERENCES terms(id),
    author_id uuid NOT NULL REFERENCES users(id),
    display_text text NOT NULL CHECK (length(btrim(display_text)) BETWEEN 1 AND 90),
    body text NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 500),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected','removed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewer_id uuid REFERENCES users(id),
    reviewed_at timestamptz,
    review_note text CHECK (length(btrim(review_note)) BETWEEN 1 AND 400),
    CHECK (reviewer_id IS DISTINCT FROM author_id),
    CHECK (
        (status = 'pending' AND reviewer_id IS NULL AND reviewed_at IS NULL AND review_note IS NULL)
        OR
        (status <> 'pending' AND reviewer_id IS NOT NULL AND reviewed_at IS NOT NULL
         AND reviewed_at >= created_at AND (status = 'approved' OR review_note IS NOT NULL))
    )
);
CREATE INDEX definitions_term_status ON definitions (term_id, status);
CREATE INDEX definitions_author_recent ON definitions (author_id, created_at DESC);
CREATE INDEX definitions_queue ON definitions (created_at) WHERE status = 'pending';
CREATE INDEX definitions_body_trgm ON definitions USING gin (body gin_trgm_ops) WHERE status = 'approved';
CREATE TABLE examples (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    definition_id uuid NOT NULL REFERENCES definitions(id) ON DELETE CASCADE,
    sentence text NOT NULL CHECK (length(btrim(sentence)) BETWEEN 1 AND 400),
    UNIQUE (definition_id, sentence)
);
CREATE INDEX examples_sentence_trgm ON examples USING gin (sentence gin_trgm_ops);

-- One explicit action per account and meaning. "We say this too" counts accounts.
CREATE TABLE usage_marks (
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    definition_id uuid NOT NULL REFERENCES definitions(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, definition_id)
);
CREATE INDEX usage_by_definition ON usage_marks (definition_id);
CREATE TABLE votes (
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    definition_id uuid NOT NULL REFERENCES definitions(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, definition_id)
);
CREATE INDEX votes_by_definition ON votes (definition_id);
CREATE TABLE bookmarks (
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    definition_id uuid NOT NULL REFERENCES definitions(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, definition_id)
);
CREATE INDEX bookmarks_by_definition ON bookmarks (definition_id);

-- Story ownership is independent of authorship, usage marks, votes and bookmarks.
-- Retain the owner's text on a soft removal. Never cascade a definition delete into stories.
CREATE TABLE private_stories (
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    definition_id uuid NOT NULL REFERENCES definitions(id) ON DELETE RESTRICT,
    story text NOT NULL CHECK (length(btrim(story)) BETWEEN 1 AND 1500),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, definition_id)
);
CREATE INDEX stories_by_definition ON private_stories (definition_id);
-- Set the authenticated UUID inside each request transaction via a bound parameter:
-- SELECT set_config('app.viewer_id', <session UUID>, true);
-- For a guest use the empty string. This session setting is trusted server context.
ALTER TABLE private_stories ENABLE ROW LEVEL SECURITY;
ALTER TABLE private_stories FORCE ROW LEVEL SECURITY;
CREATE POLICY story_owner ON private_stories
    USING (user_id = nullif(current_setting('app.viewer_id', true),'')::uuid)
    WITH CHECK (user_id = nullif(current_setting('app.viewer_id', true),'')::uuid);
ALTER TABLE bookmarks ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookmarks FORCE ROW LEVEL SECURITY;
CREATE POLICY bookmark_owner ON bookmarks
    USING (user_id = nullif(current_setting('app.viewer_id', true),'')::uuid)
    WITH CHECK (user_id = nullif(current_setting('app.viewer_id', true),'')::uuid);

-- One active model. Embed reviewed public text only. Do not use private_stories as input.
CREATE TABLE definition_embeddings (
    definition_id uuid PRIMARY KEY REFERENCES definitions(id) ON DELETE CASCADE,
    model text NOT NULL CHECK (model = 'text-embedding-3-small'),
    input_hash text NOT NULL CHECK (length(btrim(input_hash)) > 0),
    embedding vector(1536) NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Inserts race safely with withdrawal. App code still checks ownership and permissions.
CREATE FUNCTION require_public_definition() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM 1 FROM definitions WHERE id = NEW.definition_id AND status = 'approved' FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'An approved meaning is required' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER usage_public BEFORE INSERT OR UPDATE ON usage_marks
    FOR EACH ROW EXECUTE FUNCTION require_public_definition();
CREATE TRIGGER votes_public BEFORE INSERT OR UPDATE ON votes
    FOR EACH ROW EXECUTE FUNCTION require_public_definition();
CREATE TRIGGER bookmarks_public BEFORE INSERT OR UPDATE ON bookmarks
    FOR EACH ROW EXECUTE FUNCTION require_public_definition();
CREATE TRIGGER embedding_public BEFORE INSERT OR UPDATE ON definition_embeddings
    FOR EACH ROW EXECUTE FUNCTION require_public_definition();

CREATE FUNCTION require_story_target() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM 1 FROM definitions WHERE id = NEW.definition_id
        AND (status = 'approved' OR author_id = NEW.user_id) FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Story target unavailable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER story_target BEFORE INSERT OR UPDATE OF user_id, definition_id ON private_stories
    FOR EACH ROW EXECUTE FUNCTION require_story_target();

-- API contract for public reads. The vector worker reads only the first view.
CREATE VIEW approved_text AS
SELECT d.id AS definition_id, t.id AS term_id, t.language_tag, t.normalized_text,
       d.display_text, d.body,
       COALESCE((SELECT array_agg(e.sentence ORDER BY e.id) FROM examples e
                 WHERE e.definition_id=d.id), ARRAY[]::text[]) AS examples
FROM terms t JOIN definitions d ON d.term_id=t.id
WHERE d.status='approved';

CREATE VIEW public_dictionary AS
SELECT a.*, u.username AS contributor, d.reviewed_at AS published_at,
       (SELECT count(*) FROM usage_marks x WHERE x.definition_id=a.definition_id) AS usage_count,
       (SELECT count(*) FROM votes v WHERE v.definition_id=a.definition_id) AS helpful_count
FROM approved_text a JOIN definitions d ON d.id=a.definition_id JOIN users u ON u.id=d.author_id;

-- Every vector query, including related words, must use this view.
CREATE VIEW searchable_embeddings AS
SELECT a.definition_id, a.term_id, e.embedding, e.model
FROM approved_text a JOIN definition_embeddings e ON e.definition_id=a.definition_id;

-- No private story fields or joins in the moderation queue.
CREATE VIEW review_queue AS
SELECT d.id AS definition_id, d.author_id, d.created_at, d.display_text, t.language_tag, d.body,
       COALESCE((SELECT array_agg(e.sentence ORDER BY e.id) FROM examples e
                 WHERE e.definition_id=d.id), ARRAY[]::text[]) AS examples
FROM definitions d JOIN terms t ON t.id=d.term_id WHERE d.status='pending';

-- Approve/reject using a conditional UPDATE. The API derives reviewer_id from login,
-- checks the moderator role and disallows editing published text in place.
-- In one transaction mark a takedown as removed and erase its stored embedding.
CREATE FUNCTION clear_removed_embedding() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM definition_embeddings WHERE definition_id=OLD.id;
    RETURN NEW;
END;
$$;
CREATE TRIGGER embedding_cleanup AFTER UPDATE OF status ON definitions
    FOR EACH ROW WHEN (OLD.status='approved' AND NEW.status<>'approved')
    EXECUTE FUNCTION clear_removed_embedding();
