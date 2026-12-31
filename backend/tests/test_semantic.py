"""Run against a dedicated migrated database. No external requests or real accounts."""

import json
import os
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from wordlings import create_app, db, indexing, semantic
from wordlings import embeddings as ai

from .helpers import send
from .test_community import proposal, review, submit

URL = "/api/search/meaning"
OPTIONS = "/api/search/options"
CLOUD = {
    "AI_PROVIDER": "cloudflare",
    "CLOUDFLARE_ACCOUNT_ID": "a" * 32,
    "CLOUDFLARE_API_TOKEN": "fake-token",
}


def unit(i, n=1024):
    return [0.0] * i + [1.0] + [0.0] * (n - 1 - i)


@pytest.fixture
def worker():
    instance = create_app(
        {
            "TESTING": True,
            **CLOUD,
            "SQLALCHEMY_DATABASE_URI": os.environ["TEST_INDEXER_URL"],
        }
    )
    yield instance
    with instance.app_context():
        db.engine.dispose()


def test_public_encoder_permission_boundary(worker, app):
    with worker.app_context():
        assert db.session.scalar(text("select current_user")) == "wordlings_indexer"
        for table in [
            "private_stories",
            "definitions",
            "web_sessions",
            "users",
            "usage_marks",
            "bookmarks",
            "review_queue",
            "public_dictionary",
            "definition_embeddings",
        ]:
            assert not db.session.scalar(
                text(
                    "select has_table_privilege(current_user,:t,'SELECT,INSERT,UPDATE,DELETE')"
                ),
                {"t": table},
            )
        assert db.session.scalar(text("select count(*) from embedding_inputs")) == 16
    with app.app_context():
        assert not db.session.scalar(
            text(
                "select has_function_privilege(current_user,'store_embedding(uuid,text,text,vector)','EXECUTE')"
            )
        )


def test_consent_csrf_and_validation(app, monkeypatch):
    app.config.update(AI_PROVIDER="off")
    client = app.test_client()
    monkeypatch.setattr(ai, "embed", lambda _: pytest.fail("No model calls permitted"))
    q = {"provider": "local", "q": "Doorway tax"}
    assert client.get(OPTIONS).json == {"provider": "off"}
    assert send(client, URL, q).json["mode"] == "words"
    app.config.update(CLOUD)
    assert client.get(OPTIONS).json == {"provider": "cloudflare"}
    assert send(client, URL, q).json["reason"] == "changed"
    assert client.post(URL, json=q).status_code == 400
    for extra in [
        {"q": " "},
        {"q": "x" * 201},
        {"q": "bad\x00"},
        {"story": "private"},
        {"user_id": "abc"},
        {"provider": "other"},
    ]:
        assert send(client, URL, {**q, **extra}).status_code == 422
    app.config.update(CLOUDFLARE_API_TOKEN="")
    assert client.get(OPTIONS).json["provider"] == "off"


def test_cloudflare_request_and_response_validation(app, monkeypatch):
    app.config.update(CLOUD)
    calls = []
    body = {"success": True, "result": {"data": [unit(0)]}}
    response = SimpleNamespace(status=200, read=lambda size: json.dumps(body).encode())

    class LocalDouble:
        def __init__(self, host, timeout):
            assert host == "api.cloudflare.com" and 0 < timeout <= 5

        def request(self, method, path, payload, headers):
            calls.append((method, path, json.loads(payload), headers))

        def getresponse(self):
            return response

        def close(self):
            pass

    monkeypatch.setattr(ai.http.client, "HTTPSConnection", LocalDouble)
    with app.app_context():
        assert ai.embed(["Olá"]) == [unit(0)]
        assert len(calls) == 1
        method, path, payload, headers = calls[0]
        assert method == "POST" and path.endswith("/ai/run/@cf/baai/bge-m3")
        assert (
            payload == {"text": ["Olá"]}
            and headers["Authorization"] == "Bearer fake-token"
        )
        for invalid in [
            [],
            [unit(0), unit(1)],
            [unit(0, 384)],
            [[0] * 1024],
            [[float("nan")] * 1024],
            [["1"] * 1024],
        ]:
            body["result"]["data"] = invalid
            with pytest.raises(ai.Unavailable, match="invalid"):
                ai.embed(["x"])
        response.status = 429
        with pytest.raises(ai.Unavailable, match="quota"):
            ai.embed(["x"])


@pytest.mark.parametrize("cause", ["timeout", "quota", "provider", "invalid"])
def test_fallback_does_not_retry_or_leak_payload(app, monkeypatch, cause):
    app.config.update(CLOUD)
    monkeypatch.setattr(semantic, "ready", lambda mode: True)
    calls = []

    def fail(lines):
        calls.append(lines)
        if cause == "timeout":
            raise TimeoutError("secret diagnostic")
        if cause == "provider":
            raise RuntimeError("secret diagnostic")
        raise ai.Unavailable(cause)

    monkeypatch.setattr(ai, "cloudflare", fail)
    r = send(app.test_client(), URL, {"q": "Doorway tax", "provider": "cloudflare"})
    assert calls == [["Doorway tax"]]
    assert (
        r.status_code == 200 and r.json["mode"] == "words" and r.json["reason"] == cause
    )
    assert len(r.json["items"]) == 2 and "secret" not in r.text


def test_description_rate_limit_and_empty_index(app, monkeypatch):
    app.config.update(CLOUD, MEANING_PER_MINUTE=1)
    monkeypatch.setattr(ai, "embed", lambda _: pytest.fail("Index is empty"))
    monkeypatch.setattr(semantic, "ready", lambda mode: False)
    client = app.test_client()
    q = {"q": "Doorway tax", "provider": "cloudflare"}
    assert send(client, URL, q).json["reason"] == "indexing"
    assert send(client, URL, q).json["reason"] == "limit"
    assert len(client.get("/api/terms?q=Doorway+tax").json["items"]) == 2


def test_public_index_and_cached_neighbors(
    worker, app, create_member, owner, monkeypatch
):
    app.config.update(CLOUD)
    writer, name, _ = create_member()
    mod, _, _ = create_member(True)
    draft = proposal()
    ident = submit(writer, draft)
    secret = submit(writer, proposal(body="Unreviewed limerick"))
    submitted = []
    # Use a dedicated database. Only demo entries and one fixture are indexed.
    encoder = ai.MODELS["cloudflare"]
    from wordlings.fixtures import key

    demo = [key(i) for i in range(1, 17)]
    with owner.connect() as conn:
        assert set(
            conn.scalars(text("SELECT definition_id FROM embedding_inputs"))
        ) == set(demo)
        before = conn.scalars(
            text("SELECT definition_id FROM definition_embeddings WHERE model=:m"),
            {"m": encoder},
        ).all()
    if before:
        pytest.skip("Use a clean demo database without Cloudflare vectors")

    def fake(lines):
        submitted.extend(lines)
        return [unit(0 if "breakfast ritual" in s else 1) for s in lines]

    monkeypatch.setattr(ai, "cloudflare", fake)
    try:
        with worker.app_context():
            assert indexing.index_batch() == (8, 8)
            assert indexing.index_batch() == (8, 8)
            assert indexing.index_batch() == (0, 0)
        assert len(submitted) == 16
        assert not any(
            draft["display_text"] in s or "limerick" in s or "Pancake moon" in s
            for s in submitted
        )
        assert review(mod, ident).status_code == 200
        submitted.clear()
        with worker.app_context():
            assert indexing.index_batch() == (1, 1)
            assert indexing.index_batch() == (0, 0)
        assert submitted == [
            f"{draft['body']} {draft['display_text']} (fr). {draft['example']}"
        ]
        assert all(x not in submitted[0] for x in [draft["story"], name, secret, ident])
        guest = app.test_client()
        submitted.clear()
        result = send(guest, URL, {"provider": "cloudflare", "q": "breakfast ritual"})
        assert submitted == ["breakfast ritual"]
        assert [r["definition_id"] for r in result.json["items"]] == [ident]
        assert result.json["mode"] == "meaning" and draft["story"] not in result.text
        assert guest.get(f"/api/definitions/{ident}/related").json == []
        peer = send(guest, URL, {"provider": "cloudflare", "q": "something else"}).json[
            "items"
        ][0]
        related = guest.get(
            "/api/definitions/" + peer["definition_id"] + "/related"
        ).json
        assert len({r["term_id"] for r in related}) == len(related) == 6
        assert all(x["term_id"] != peer["term_id"] for x in related)
        assert len(submitted) == 2
        monkeypatch.setattr(ai, "cloudflare", lambda lines: [unit(2)])
        assert (
            send(guest, URL, {"provider": "cloudflare", "q": "unknown"}).json["items"]
            == []
        )
        # Old results cannot be published after a wording change or takedown.
        with owner.begin() as conn:
            old = conn.scalar(
                text(
                    "select fingerprint from embedding_inputs where definition_id=:id"
                ),
                {"id": ident},
            )
            conn.execute(
                text(
                    "update examples set sentence='Revised example' where definition_id=:id"
                ),
                {"id": ident},
            )
        with worker.app_context():
            assert (
                db.session.scalar(
                    text(
                        "select count(*) from searchable_embeddings where definition_id=:id"
                    ),
                    {"id": ident},
                )
                == 0
            )
            assert not db.session.scalar(
                text("select store_embedding(:id,:model,:old,cast(:v as vector))"),
                {"id": ident, "model": encoder, "old": old, "v": json.dumps(unit(0))},
            )
            db.session.rollback()
            assert indexing.index_batch() == (1, 1)
        with owner.begin() as conn:
            conn.execute(
                text(
                    "update definitions set status='removed',review_note='Test removal' where id=:id"
                ),
                {"id": ident},
            )
            assert (
                conn.scalar(
                    text(
                        "select count(*) from definition_embeddings where definition_id=:id"
                    ),
                    {"id": ident},
                )
                == 0
            )
        assert guest.get(f"/api/definitions/{ident}").status_code == 404
    finally:
        # Synthetic vectors belong only to the dedicated test database.
        with owner.begin() as conn:
            conn.execute(
                text(
                    "DELETE FROM definition_embeddings WHERE model=:m AND definition_id=ANY(:demo)"
                ),
                {"m": encoder, "demo": demo},
            )
