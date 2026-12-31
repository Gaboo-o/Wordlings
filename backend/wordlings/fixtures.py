"""Deterministic demo data. These accounts cannot sign in."""

import json
from pathlib import Path
from uuid import UUID, uuid5

from sqlalchemy import text

from .queries import normalize

NAMESPACE = UUID("12514701-6859-413c-ad71-f84390d82635")


def key(label):
    return uuid5(NAMESPACE, str(label))


def insert_demo(conn):
    rows = json.loads(Path(__file__).with_name("demo.json").read_text(encoding="utf-8"))
    voters = [f"demo_{i:02}" for i in range(max(x["uses"] for x in rows))]
    reviewer = "DemoEditor"
    names = sorted({reviewer, *voters, *(r["author"] for r in rows)})
    conn.execute(
        text("""INSERT INTO users(id,username,password_hash,role)
          VALUES (:uid,:name,'!disabled',:role) ON CONFLICT (id) DO NOTHING"""),
        [
            {
                "uid": key(name),
                "name": name,
                "role": "moderator" if name == reviewer else "member",
            }
            for name in names
        ],
    )
    for row in rows:
        ident = row["key"]
        spelling = normalize(row["word"])
        term = key("en/" + spelling)
        conn.execute(
            text("""INSERT INTO terms(id,language_tag,normalized_text)
                             VALUES (:term,'en',:text) ON CONFLICT (id) DO NOTHING"""),
            {"term": term, "text": spelling},
        )
        definition = key(ident)
        approved = row["status"] == "approved"
        inserted = conn.execute(
            text("""
            INSERT INTO definitions(id,term_id,author_id,display_text,body,status,reviewer_id,reviewed_at)
            VALUES (:definition,:term,:author_id,:word,:meaning,:status,:reviewer,
              CASE WHEN :status='approved' THEN now() END)
            ON CONFLICT (id) DO NOTHING RETURNING id
        """),
            dict(
                row,
                definition=definition,
                term=term,
                author_id=key(row["author"]),
                reviewer=key(reviewer) if approved else None,
            ),
        ).scalar_one_or_none()
        if not inserted:
            continue
        sentences = [row["example"], *row.get("more_examples", [])]
        conn.execute(
            text("""INSERT INTO examples(id,definition_id,sentence)
                              VALUES (:id,:definition,:example)"""),
            [
                {
                    "id": key(f"example/{ident}/{i}"),
                    "definition": definition,
                    "example": sentence,
                }
                for i, sentence in enumerate(sentences)
            ],
        )
        for table, metric in [("usage_marks", "uses"), ("votes", "helpful")]:
            if row[metric]:
                conn.execute(
                    text(
                        f"INSERT INTO {table}(user_id,definition_id) VALUES (:voter,:definition)"
                    ),
                    [
                        {"voter": key(v), "definition": definition}
                        for v in voters[: row[metric]]
                    ],
                )
