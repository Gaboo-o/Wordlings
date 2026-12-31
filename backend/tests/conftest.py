"""A dedicated demo database with disposable accounts for each test."""

import os
import secrets

import pytest
from sqlalchemy import create_engine, text

from wordlings import create_app

from .helpers import SECRET, SIGNUP, send


@pytest.fixture(scope="module")
def owner():
    db = create_engine(os.environ["TEST_ADMIN_URL"], hide_parameters=True)
    yield db
    db.dispose()


@pytest.fixture
def app():
    instance = create_app(
        {
            "TESTING": True,
            "SESSION_COOKIE_SECURE": False,
            "SQLALCHEMY_DATABASE_URI": os.environ["TEST_DATABASE_URL"],
            "MEMBER_DATABASE_URL": os.environ["TEST_MEMBER_DATABASE_URL"],
        }
    )
    yield instance
    instance.extensions["members"].dispose()


@pytest.fixture
def create_member(app, owner):
    ids = []

    def create(moderator=False):
        name = "fixture_" + secrets.token_hex(7)
        c = app.test_client()
        result = send(c, SIGNUP, {"username": name, "password": SECRET})
        assert result.status_code == 201
        assert result.json["user"] == {"username": name, "role": "member"}
        with owner.begin() as conn:
            uid = conn.scalar(
                text("SELECT id FROM users WHERE username=:name"), {"name": name}
            )
            ids.append(uid)
            if moderator:
                conn.execute(
                    text("UPDATE users SET role='moderator' WHERE id=:id"), {"id": uid}
                )
        return c, name, uid

    yield create
    with owner.begin() as conn:
        # Only users created by the fixture have IDs in this list.
        for uid in ids:
            conn.execute(
                text("DELETE FROM private_stories WHERE user_id=:id"), {"id": uid}
            )
        for uid in ids:
            terms = (
                conn.execute(
                    text(
                        "DELETE FROM definitions WHERE author_id=:id RETURNING term_id"
                    ),
                    {"id": uid},
                )
                .scalars()
                .all()
            )
            for term in terms:
                conn.execute(
                    text("""DELETE FROM terms WHERE id=:term AND NOT EXISTS
                    (SELECT FROM definitions WHERE term_id=:term)"""),
                    {"term": term},
                )
        for uid in ids:
            conn.execute(text("DELETE FROM users WHERE id=:id"), {"id": uid})
