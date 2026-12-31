-- Only the user's own action rows are visible through the member connection.
-- public_dictionary still aggregates all accounts via its owner.
ALTER TABLE usage_marks ENABLE ROW LEVEL SECURITY;
ALTER TABLE votes ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_usage ON usage_marks
  USING (user_id = nullif(current_setting('app.viewer_id',true),'')::uuid)
  WITH CHECK (user_id = nullif(current_setting('app.viewer_id',true),'')::uuid);
CREATE POLICY own_votes ON votes
  USING (user_id = nullif(current_setting('app.viewer_id',true),'')::uuid)
  WITH CHECK (user_id = nullif(current_setting('app.viewer_id',true),'')::uuid);

-- The trigger locks its target to serialize with withdrawal. Keep the base
-- definitions table inaccessible to the web roles.
ALTER FUNCTION require_public_definition() SET search_path = pg_catalog, public, pg_temp;
ALTER FUNCTION require_public_definition() SECURITY DEFINER;
REVOKE ALL ON FUNCTION require_public_definition() FROM PUBLIC;

CREATE VIEW my_submissions WITH (security_barrier=true) AS
SELECT d.id AS definition_id,d.created_at,d.status,d.display_text,d.body,
       CASE WHEN d.status='rejected' THEN d.review_note END AS feedback
FROM definitions d
WHERE d.author_id=nullif(current_setting('app.viewer_id',true),'')::uuid
  AND d.status<>'removed';

CREATE VIEW reviewable WITH (security_barrier=true) AS
SELECT q.definition_id,q.created_at,q.display_text,q.language_tag,q.body,q.examples
FROM review_queue q
JOIN users u ON u.id=nullif(current_setting('app.viewer_id',true),'')::uuid
WHERE u.role='moderator' AND u.id<>q.author_id;

-- The caller writes an optional story separately inside this same transaction.
-- No story data enters either of these privileged functions.
CREATE FUNCTION submit_meaning(lang text, spelling text, label text, meaning text, sample text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
  viewer uuid := nullif(current_setting('app.viewer_id',true),'')::uuid;
  term uuid;
  result uuid;
BEGIN
  IF viewer IS NULL THEN RAISE insufficient_privilege; END IF;
  INSERT INTO public.terms(language_tag,normalized_text) VALUES (lang,spelling)
    ON CONFLICT(language_tag,normalized_text) DO UPDATE SET normalized_text=excluded.normalized_text
    RETURNING id INTO term;

  -- The term lock serializes double clicks. Never reveal another author's drafts.
  IF EXISTS(SELECT FROM public.definitions d WHERE d.term_id=term
      AND (d.status='approved' OR (d.author_id=viewer AND d.status='pending'))
      AND lower(regexp_replace(d.body,'[[:space:]]+',' ','g'))=
          lower(regexp_replace(meaning,'[[:space:]]+',' ','g'))) THEN
    RETURN NULL;
  END IF;

  INSERT INTO public.definitions(term_id,author_id,display_text,body)
    VALUES(term,viewer,label,meaning) RETURNING id INTO result;
  IF sample IS NOT NULL THEN
    INSERT INTO public.examples(definition_id,sentence) VALUES (result,sample);
  END IF;
  RETURN result;
END;
$$;
REVOKE ALL ON FUNCTION submit_meaning(text,text,text,text,text) FROM PUBLIC;

CREATE FUNCTION decide_meaning(target uuid, verdict text, reason text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
  reviewer uuid := nullif(current_setting('app.viewer_id',true),'')::uuid;
  submitted public.definitions%ROWTYPE;
BEGIN
  IF NOT EXISTS(SELECT FROM public.users WHERE id=reviewer AND role='moderator') THEN
    RETURN 'forbidden';
  END IF;
  IF verdict NOT IN ('approved','rejected') OR verdict IS NULL
    OR (verdict='rejected' AND coalesce(btrim(reason),'')='') THEN RETURN 'invalid'; END IF;
  SELECT * INTO submitted FROM public.definitions WHERE id=target;
  IF NOT FOUND THEN RETURN 'missing'; END IF;
  IF submitted.author_id=reviewer THEN RETURN 'self'; END IF;
  PERFORM 1 FROM public.terms WHERE id=submitted.term_id FOR UPDATE;
  IF verdict='approved' AND EXISTS (
      SELECT FROM public.definitions d WHERE d.term_id=submitted.term_id AND d.status='approved'
        AND d.id<>target AND lower(regexp_replace(d.body,'[[:space:]]+',' ','g'))=
                             lower(regexp_replace(submitted.body,'[[:space:]]+',' ','g'))
    ) THEN RETURN 'duplicate'; END IF;
  UPDATE public.definitions SET status=verdict, reviewer_id=reviewer, reviewed_at=clock_timestamp(),
    review_note=CASE WHEN verdict='rejected' THEN reason END
    WHERE id=target AND status='pending' AND author_id<>reviewer;
  IF NOT FOUND THEN RETURN 'reviewed'; END IF;
  RETURN verdict;
END;
$$;
REVOKE ALL ON FUNCTION decide_meaning(uuid,text,text) FROM PUBLIC;
