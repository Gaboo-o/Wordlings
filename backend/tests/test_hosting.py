"""Public demo configuration and its optional indexer. No external service needed."""

import os

import pytest
from sqlalchemy import text

from wordlings import create_app
from wordlings import embeddings as ai
from wordlings.hosting import client_address, sync_index
from wordlings.neon import SetupError, login_urls, neon_owner

from .test_community import proposal, review, submit

DIRECT = "postgresql://owner:pretend@ep-test.us-west-2.aws.neon.tech/neondb"


def test_neon_login_files(tmp_path):
    p = tmp_path / "render.env"
    owner = neon_owner(DIRECT + "?sslmode=disable&host=other")
    assert owner.query == {
        "sslmode": "verify-full",
        "sslrootcert": "system",
        "channel_binding": "require",
    }
    urls = login_urls(owner, p)
    assert login_urls(owner, p) == urls
    assert len({url.password for url in urls.values()}) == 3
    assert "pretend" not in p.read_text()
    assert p.stat().st_mode & 0o777 == 0o600
    with pytest.raises(SetupError):
        login_urls(owner.set(database="other"), p)
    p.chmod(0o644)
    with pytest.raises(SetupError):
        login_urls(owner, p)


@pytest.mark.parametrize(
    "bad",
    [
        DIRECT.replace("ep-test.", "ep-test-pooler."),
        DIRECT.replace(".tech", ".tech.invalid"),
        DIRECT.replace("owner", "wordlings_reader"),
        "invalid",
    ],
)
def test_bad_endpoints(bad):
    with pytest.raises(SetupError):
        neon_owner(bad)


def test_liveness_and_hosted_guards(monkeypatch, tmp_path):
    urls = login_urls(neon_owner(DIRECT), tmp_path / "render.env")
    cfg = {
        "HOSTED": True,
        "SESSION_COOKIE_SECURE": True,
        "SQLALCHEMY_DATABASE_URI": urls["DATABASE_URL"],
        "MEMBER_DATABASE_URL": urls["MEMBER_DATABASE_URL"],
        "INDEXER_DATABASE_URL": urls["INDEXER_DATABASE_URL"],
        "AI_PROVIDER": "cloudflare",
        "CLOUDFLARE_API_TOKEN": "",
    }
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError):
        create_app(cfg)
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    for wrong in (
        {"SESSION_COOKIE_SECURE": False},
        {"MEMBER_DATABASE_URL": None},
        {"INDEXER_DATABASE_URL": urls["DATABASE_URL"]},
        {
            "INDEXER_DATABASE_URL": urls["INDEXER_DATABASE_URL"].set(
                database="different"
            )
        },
        {
            "SQLALCHEMY_DATABASE_URI": urls["DATABASE_URL"].update_query_dict(
                {"sslmode": "disable"}
            )
        },
    ):
        with pytest.raises(RuntimeError):
            create_app({**cfg, **wrong})
    app = create_app(cfg)
    client = app.test_client()
    resp = client.get("/livez")
    assert resp.json == {"status": "ok"}
    assert "frame-ancestors 'none'" in resp.headers["Content-Security-Policy"]
    assert client.get("/api/search/options").json == {"provider": "off"}
    resp = client.get("/api/auth/me", headers={"X-Forwarded-Proto": "https"})
    assert "Secure" in resp.headers.get("Set-Cookie", "")
    for header, expected in [("bad", "127.0.0.1"), ("2001:db8::1", "2001:db8::1")]:
        with app.test_request_context(
            "/",
            headers={"CF-Connecting-IP": header},
            environ_base={"REMOTE_ADDR": "127.0.0.1"},
        ):
            assert client_address() == expected


def test_hosted_only_indexes_approved_item(app, create_member, monkeypatch, owner):
    writer, _, _ = create_member()
    reviewer, _, _ = create_member(moderator=True)
    app.config.update(
        HOSTED=True,
        INDEXER_DATABASE_URL=os.environ["TEST_INDEXER_URL"],
        AI_PROVIDER="cloudflare",
        CLOUDFLARE_ACCOUNT_ID="a" * 32,
        CLOUDFLARE_API_TOKEN="fake",
    )
    batches = []

    def embed(words):
        batches.append(words)
        return [[1.0] + [0.0] * 1023 for _ in words]

    monkeypatch.setattr(ai, "embed", embed)
    ident = submit(writer, proposal())
    assert not batches
    assert review(reviewer, ident).status_code == 200
    assert len(batches) == 1 and len(batches[0]) == 1
    assert "breakfast" in batches[0][0] and "teapot" not in batches[0][0]
    with owner.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM searchable_embeddings WHERE definition_id=:id"
                ),
                {"id": ident},
            )
            == 1
        )

    def offline(words):
        raise ai.Unavailable("timeout")

    monkeypatch.setattr(ai, "embed", offline)
    ident = submit(writer, proposal())
    assert review(reviewer, ident).json["status"] == "approved"
    with app.app_context():
        sync_index()
