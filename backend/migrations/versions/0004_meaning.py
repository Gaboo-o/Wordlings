"""Separate embedding models and keep only up-to-date approved text searchable."""

from pathlib import Path

from alembic import op

revision = "0004_meaning"
down_revision = "0003_community"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        (Path(__file__).parents[1] / "sql" / "0004_meaning.sql").read_text(
            encoding="utf-8"
        )
    )


def downgrade():
    # Drop derived Phase 5 caches only. User entries and the old vector space survive.
    op.execute("""
        DROP FUNCTION store_embedding(uuid,text,text,vector);
        DROP VIEW searchable_embeddings;
        DROP VIEW embedding_inputs;
        DELETE FROM definition_embeddings WHERE model <> 'text-embedding-3-small';
        ALTER TABLE definition_embeddings
          DROP CONSTRAINT definition_embeddings_pkey,
          DROP CONSTRAINT valid_encoder,
          ALTER COLUMN embedding TYPE vector(1536);
        ALTER TABLE definition_embeddings
          ADD PRIMARY KEY (definition_id),
          ADD CONSTRAINT definition_embeddings_model_check CHECK (model='text-embedding-3-small');
        CREATE VIEW searchable_embeddings AS
          SELECT a.definition_id, a.term_id, e.embedding, e.model
          FROM approved_text a JOIN definition_embeddings e ON e.definition_id=a.definition_id;
    """)
