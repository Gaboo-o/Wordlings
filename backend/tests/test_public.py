"""Run these read-only integration checks against the seeded demo database."""

import json
import os
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import text

from wordlings import create_app, db
from wordlings.fixtures import key

DOORWAY = str(key("en/doorway tax"))
PUBLISHED = [str(key(i)) for i in (1, 15)]
PENDING = [str(key(i)) for i in (17, 18)]


@pytest.fixture(scope="session")
def app():
    if not os.environ.get("TEST_DATABASE_URL"):
        pytest.fail(
            "Set TEST_DATABASE_URL to the seeded reader URL or use the Compose test service."
        )
    return create_app(
        {"TESTING": True, "SQLALCHEMY_DATABASE_URI": os.environ["TEST_DATABASE_URL"]}
    )


@pytest.fixture
def client(app):
    return app.test_client()


def lookup(client, query, **options):
    response = client.get("/api/terms", query_string=dict(q=query, **options))
    assert response.status_code == 200
    return response.json


def test_reader_privileges(app, client):
    assert client.get("/api/health").json == {"status": "ok"}
    with app.app_context():
        assert db.session.scalar(text("SELECT current_user")) == "wordlings_reader"
        assert not db.session.scalar(
            text("""SELECT rolsuper OR rolbypassrls OR rolcreaterole
            FROM pg_roles WHERE rolname=current_user""")
        )
        for name in [
            "users",
            "definitions",
            "terms",
            "examples",
            "usage_marks",
            "votes",
            "review_queue",
            "private_stories",
            "bookmarks",
            "definition_embeddings",
        ]:
            assert not db.session.scalar(
                text(
                    "SELECT has_table_privilege(current_user, :name, 'SELECT,INSERT,UPDATE,DELETE')"
                ),
                {"name": name},
            ), name
        assert not db.session.scalar(
            text(
                "SELECT has_table_privilege(current_user, 'public_dictionary', 'INSERT,UPDATE,DELETE')"
            )
        )


def test_two_meanings_one_spelling(client):
    rows = lookup(client, "Doorway tax")["items"]
    assert [r["definition_id"] for r in rows] == PUBLISHED
    assert {r["term_id"] for r in rows} == {DOORWAY}
    assert [r["usage_count"] for r in rows] == [38, 12]
    assert [r["helpful_count"] for r in rows] == [14, 6]
    assert rows[0]["contributor"] == "Maya"
    assert "extra ten minutes" in rows[0]["body"]
    assert "dog" in rows[1]["body"]
    assert rows == client.get(f"/api/terms/{DOORWAY}").json
    for row in rows:
        assert client.get("/api/definitions/" + row["definition_id"]).json == row
        assert set(row) == {
            "term_id",
            "definition_id",
            "body",
            "contributor",
            "usage_count",
            "helpful_count",
            "display_text",
            "examples",
            "language_tag",
        }
        assert row["examples"]


@pytest.mark.parametrize(
    "query", ["  DOORWAY   tax ", "Doorway—Tax", "Ｄoorway tax", "dorway tax"]
)
def test_normalization_and_spelling(client, query):
    assert [r["definition_id"] for r in lookup(client, query)["items"]] == PUBLISHED


def test_meaning_and_examples_are_searchable(client):
    for query, i in [
        ("ten minutes", 0),
        ("stuck saying goodbye", 0),
        ("puppy", 1),
        ("cuddles", 1),
    ]:
        assert lookup(client, query)["items"][0]["definition_id"] == PUBLISHED[i]


@pytest.mark.parametrize(
    "query", ["Pancake moon", "extra chore", "doorstep broom", "batter", "%", "_"]
)
def test_no_hits_for_pending_content_or_wildcards(client, query):
    assert lookup(client, query) == {"items": [], "next_cursor": None}


@pytest.mark.parametrize("ident", PENDING + [str(UUID(int=0))])
def test_unavailable_ids_have_identical_public_responses(client, ident):
    for path in (
        f"/api/definitions/{ident}",
        f"/api/definitions/{ident}/related",
        f"/meaning/{ident}",
    ):
        response = client.get(path)
        assert response.status_code == 404
        assert response.json["message"] == "Meaning not found."
    assert lookup(client, "", cursor=ident)["items"] == []


def test_unpublished_term_and_random_discovery(client):
    assert client.get("/api/terms/" + str(key("en/pancake moon"))).status_code == 404
    visible = {r["definition_id"] for r in lookup(client, "")["items"]}
    assert len(visible) == 16
    assert not visible.intersection(PENDING)
    labels = client.get("/api/discover").json
    assert len(labels) == len({r["display_text"] for r in labels}) == 15
    for row in labels:
        assert set(row) == {"display_text", "definition_id"}
        assert row["definition_id"] in visible
        assert row["display_text"] != "Pancake moon"
    for ident in visible:
        neighbors = client.get(f"/api/definitions/{ident}/related")
        assert neighbors.status_code == 200
        assert len(neighbors.json) == len({r["term_id"] for r in neighbors.json}) <= 6
        assert {r["definition_id"] for r in neighbors.json} <= visible - {ident}
        if ident in PUBLISHED:
            assert all(r["term_id"] != DOORWAY for r in neighbors.json)


def test_cursor_visits_each_meaning_once(client):
    expected = lookup(client, "")["items"]
    rows = []
    cursor = None
    for _ in range(6):
        page = lookup(client, "", limit=3, cursor=cursor)
        rows.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert cursor is None and rows == expected


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 51}, {"q": "x" * 201}, {"cursor": "abc"}, {"q": "x\x00y"}],
)
def test_validation(client, params):
    assert client.get("/api/terms", query_string=params).status_code == 422


def test_read_only_and_json_404(client):
    assert client.post("/api/terms", json={"q": "test"}).status_code == 405
    assert client.get("/api/terms/not-a-uuid").status_code == 404
    assert client.get("/api/unknown").is_json


def test_schema_snapshot(client):
    snapshot = Path(__file__).parents[2] / "docs" / "openapi.json"
    assert client.get("/api/openapi.json").json == json.loads(snapshot.read_text())


def test_browser_gets_a_recovery_page_but_no_unpublished_text(
    client, app, tmp_path, monkeypatch
):
    monkeypatch.setitem(app.config, "WEB_DIST", str(tmp_path))
    (tmp_path / "index.html").write_text("<main>Wordlings</main>")
    browser = "text/html,application/xhtml+xml,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7"
    for ident in PENDING:
        response = client.get(f"/meaning/{ident}", headers={"Accept": browser})
        assert response.status_code == 404
        assert response.mimetype == "text/html"
        assert response.text == "<main>Wordlings</main>"
        assert client.get(
            f"/api/definitions/{ident}", headers={"Accept": browser}
        ).is_json
