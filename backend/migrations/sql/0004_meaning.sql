-- Each encoder owns an independent vector space. Keep older rows reversible.
DROP VIEW searchable_embeddings;
ALTER TABLE definition_embeddings
  DROP CONSTRAINT definition_embeddings_model_check,
  DROP CONSTRAINT definition_embeddings_pkey,
  ALTER COLUMN embedding TYPE vector;
ALTER TABLE definition_embeddings
  ADD PRIMARY KEY (definition_id,model),
  ADD CONSTRAINT valid_encoder CHECK (
    (model='text-embedding-3-small' AND vector_dims(embedding)=1536)
    OR (model='minilm-multi-int8-v1' AND vector_dims(embedding)=384)
    OR (model='@cf/baai/bge-m3' AND vector_dims(embedding)=1024)
  );

-- Both the read and write paths use exactly this public projection. Rewording
-- or removing a public example makes stale vectors invisible immediately.
CREATE VIEW embedding_inputs WITH (security_barrier=true) AS
  SELECT definition_id,term_id,content,
         encode(sha256(convert_to(content,'UTF8')),'hex') AS fingerprint
  FROM (
    SELECT definition_id, term_id, body || ' ' || display_text || ' (' ||
      language_tag || '). ' || array_to_string(examples,' ') AS content
    FROM approved_text
  ) p;

CREATE VIEW searchable_embeddings WITH (security_barrier=true) AS
  SELECT a.definition_id,a.term_id,e.embedding,e.model
  FROM embedding_inputs a JOIN definition_embeddings e USING (definition_id)
  WHERE e.input_hash=a.fingerprint;

-- Network calls finish before opening this transaction. Recheck approval and
-- content before committing, including when moderation raced the job.
CREATE FUNCTION store_embedding(target uuid, encoder text, expected text, value vector)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
  PERFORM 1 FROM public.definitions WHERE id=target AND status='approved' FOR SHARE;
  IF NOT FOUND OR NOT EXISTS (
    SELECT FROM public.embedding_inputs WHERE definition_id=target AND fingerprint=expected
  ) THEN RETURN false; END IF;
  INSERT INTO public.definition_embeddings (definition_id,model,input_hash,embedding)
    VALUES(target,encoder,expected,value)
  ON CONFLICT (definition_id,model) DO UPDATE
    SET embedding=excluded.embedding,input_hash=excluded.input_hash,updated_at=now();
  RETURN true;
END;
$$;
REVOKE ALL ON FUNCTION store_embedding(uuid,text,text,vector) FROM PUBLIC;
