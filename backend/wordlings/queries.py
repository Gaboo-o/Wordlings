"""The API login can read only the approved public view."""

import re
import unicodedata

from sqlalchemy import text

from . import db


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[-‐‑–—\s]+", " ", value).strip()


COLUMNS = """definition_id, term_id, language_tag, display_text, body, examples,
             contributor, usage_count, helpful_count"""

# Lexical search is the baseline for later comparison with embeddings. Query
# strings are data, including percent and underscore characters.
SEARCH = text(f"""
WITH ranked AS (
    SELECT {COLUMNS}, normalized_text,
      CASE
        WHEN :q = '' THEN 1
        WHEN normalized_text = :q THEN 6
        WHEN starts_with(normalized_text, :q) THEN 5
        WHEN strpos(normalized_text, :q) > 0 THEN 4
        WHEN strpos(lower(body), :q) > 0 OR EXISTS (
          SELECT 1 FROM unnest(examples) s WHERE strpos(lower(s), :q) > 0
        ) THEN 3
        WHEN length(:q) >= 4 AND normalized_text % :q
          AND similarity(normalized_text, :q) >= 0.42 THEN 2
        WHEN to_tsvector('english', body || ' ' || array_to_string(examples, ' '))
          @@ plainto_tsquery('english', :q) THEN 1
        ELSE 0
      END AS priority,
      similarity(normalized_text, :q) AS likeness
    FROM public_dictionary
), numbered AS (
    SELECT *, row_number() OVER (
      ORDER BY priority DESC, likeness DESC, normalized_text,
               usage_count DESC, definition_id
    ) AS ordinal FROM ranked WHERE priority > 0
)
SELECT {COLUMNS} FROM numbered
WHERE ordinal > CASE WHEN CAST(:cursor AS uuid) IS NULL THEN 0 ELSE
   (SELECT ordinal FROM numbered WHERE definition_id=CAST(:cursor AS uuid)) END
ORDER BY ordinal LIMIT :size
""")


def search(query, limit, cursor):
    rows = list(
        db.session.execute(
            SEARCH, {"q": normalize(query), "cursor": cursor, "size": limit + 1}
        ).mappings()
    )
    return {
        "items": rows[:limit],
        "next_cursor": rows[limit - 1]["definition_id"] if len(rows) > limit else None,
    }


def one(definition_id):
    return (
        db.session.execute(
            text(f"SELECT {COLUMNS} FROM public_dictionary WHERE definition_id=:id"),
            {"id": definition_id},
        )
        .mappings()
        .one_or_none()
    )


def meanings(term_id):
    return (
        db.session.execute(
            text(f"""SELECT {COLUMNS} FROM public_dictionary WHERE term_id=:id
            ORDER BY usage_count DESC, definition_id"""),
            {"id": term_id},
        )
        .mappings()
        .all()
    )


def discover():
    # One candidate per spelling. Avoid serving any private/moderation data on home.
    return (
        db.session.execute(
            text("""
        SELECT definition_id, display_text FROM (
          SELECT DISTINCT ON (term_id) definition_id, display_text
          FROM public_dictionary
          WHERE char_length(display_text) <= 24
          ORDER BY term_id, usage_count DESC, definition_id
        ) candidates ORDER BY random() LIMIT 24
    """)
        )
        .mappings()
        .all()
    )


def related(definition_id):
    """Rank neighboring terms by shared English stems, one result per term."""
    return (
        db.session.execute(
            text(f"""
    WITH words AS (
      SELECT d.*, tsvector_to_array(ts_delete(to_tsvector('english',
         display_text || ' ' || body || ' ' || array_to_string(examples, ' ')
      ), ARRAY['everyon', 'someon', 'someth', 'said', 'go', 'get']::text[])) AS stems FROM public_dictionary d
    ), ranked AS (
      SELECT w.*, cardinality(ARRAY(
          SELECT unnest(w.stems) INTERSECT SELECT unnest(p.stems)
      )) AS shared
      FROM words w JOIN words p ON w.term_id <> p.term_id
      WHERE p.definition_id=:id
    ), unique_terms AS (
      SELECT DISTINCT ON (term_id) * FROM ranked WHERE shared > 0
      ORDER BY term_id, shared DESC, definition_id
    )
    SELECT {COLUMNS} FROM unique_terms
    ORDER BY shared DESC, usage_count DESC, definition_id LIMIT 6
    """),
            {"id": definition_id},
        )
        .mappings()
        .all()
    )
