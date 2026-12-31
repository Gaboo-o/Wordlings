"""Exercise genuine web sessions and RLS in a dedicated demo database.

Only the fixture setup/cleanup uses the owner. Requests use the two service roles.
"""

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from wordlings.fixtures import key

from .helpers import ME, SECRET, SIGNUP, send

LOGIN = "/api/auth/login"
LOGOUT = "/api/auth/logout"
WORDS = "/api/me/words"
STORY = "/api/me/stories/"
A = STORY + str(key(1))
B = STORY + str(key(15))


def write(client, body, path=A):
    return send(client, path, {"story": body}, method="PUT")


def test_unauthenticated_and_csrf(app):
    c = app.test_client()
    guest = c.get(ME)
    assert guest.json["user"] is None
    assert "private" in guest.headers["Cache-Control"]
    assert (
        "HttpOnly" in guest.headers["Set-Cookie"]
        and "SameSite=Lax" in guest.headers["Set-Cookie"]
    )
    for url in (A, WORDS):
        assert c.get(url).status_code == 401
    assert write(c, "unavailable").status_code == 401
    for path in [LOGIN, SIGNUP, LOGOUT]:
        assert c.post(path, json={}).status_code == 400
    assert c.put(A, json={"story": "no token"}).status_code == 400
    assert c.delete(A).status_code == 400


def test_credentials_session_replay_and_login(create_member, app, owner):
    c, name, uid = create_member()
    with owner.connect() as conn:
        hashed = conn.scalar(
            text("SELECT password_hash FROM users WHERE id=:id"), {"id": uid}
        )
        assert hashed.startswith("scrypt:") and SECRET not in hashed
    assert write(c, "A story that survives login").status_code == 200
    old = c.get_cookie("wordlings").value
    csrf = c.get(ME).json["csrf_token"]
    assert send(c, LOGOUT).json["user"] is None
    assert c.get(A).status_code == 401
    duplicate = app.test_client()
    duplicate.set_cookie("wordlings", old)
    assert duplicate.get(ME).json["user"] is None
    assert duplicate.get(WORDS).status_code == 401
    creds = {"username": name.upper(), "password": SECRET}
    assert send(c, LOGIN, creds, token=csrf).status_code == 400
    assert send(c, SIGNUP, creds).status_code == 409
    assert send(c, LOGIN, {**creds, "password": "wrong"}).status_code == 401
    assert send(c, LOGIN, creds).json["user"]["username"] == name
    assert c.get(A).json["story"] == "A story that survives login"
    with owner.begin() as conn:
        conn.execute(
            text("UPDATE web_sessions SET expires_at=now() WHERE user_id=:id"),
            {"id": uid},
        )
    assert c.get(WORDS).status_code == 401


def test_writers_moderator_and_public_routes(create_member, app):
    writer, _, _ = create_member()
    sibling, _, _ = create_member()
    mod, _, _ = create_member(moderator=True)
    assert mod.get(ME).json["user"]["role"] == "moderator"
    one = "Café blueberry marmot"
    two = "Quiet marzipan giraffe"
    assert write(writer, one).json["story"] == one
    assert sibling.get(A).json["story"] is None
    assert write(sibling, two).json["story"] == two
    assert writer.get(B).json["story"] is None
    assert writer.get(A).json["story"] == one
    assert [r["story"] for r in sibling.get(WORDS).json["items"]] == [two]
    assert mod.get(A).json["story"] is None
    assert mod.get(WORDS).json["items"] == []
    assert send(mod, A, method="DELETE").status_code == 204
    assert write(mod, "A separate notebook").status_code == 200
    assert writer.get(A).json["story"] == one
    for c in [app.test_client(), mod, writer]:
        for path in (
            "/api/terms",
            "/api/discover",
            f"/api/definitions/{key(1)}",
            f"/api/definitions/{key(1)}/related",
        ):
            data = c.get(path).text
            assert one not in data and two not in data
        assert (
            c.get("/api/terms", query_string={"q": "marzipan giraffe"}).json["items"]
            == []
        )
    assert write(writer, "Revised text").status_code == 200
    assert len(writer.get(WORDS).json["items"]) == 1
    assert send(writer, A, method="DELETE").status_code == 204
    assert writer.get(A).json["story"] is None
    assert sibling.get(A).json["story"] == two


def test_authority_and_input_validation(app, create_member):
    c = app.test_client()
    base = {"username": "invented_name", "password": SECRET}
    for addition in [
        {"role": "moderator"},
        {"id": str(uuid4())},
        {"password": "short"},
        {"username": "a"},
    ]:
        assert send(c, SIGNUP, {**base, **addition}).status_code == 422
    assert (
        send(c, LOGIN, {"username": "DemoEditor", "password": SECRET}).status_code
        == 401
    )
    c, _, _ = create_member()
    for body in [
        {"story": "forged", "user_id": str(key(1))},
        {"role": "moderator", "story": "draft"},
        {"story": " "},
        {"story": "x" * 1501},
        {"story": "a\x00b"},
    ]:
        assert send(c, A, body, "PUT").status_code == 422
    for i in [17, 18]:
        hidden = STORY + str(key(i))
        assert c.get(hidden).status_code == 404
        assert write(c, "unavailable", hidden).status_code == 404
    assert c.get(A + "?user_id=" + str(key(1))).status_code == 422
    assert c.get(A).json["story"] is None
    assert (
        write(c, "Été à la maison!\n新しい言葉").json["story"]
        == "Été à la maison!\n新しい言葉"
    )


def test_row_policy_limits_even_unfiltered_sql(create_member, app):
    alice, _, uid = create_member()
    bob, _, other = create_member()
    assert write(alice, "Alice's story").status_code == 200
    assert write(bob, "Bob's story").status_code == 200
    member = app.extensions["members"]
    with member.connect() as conn:
        with conn.begin():
            assert conn.scalar(text("SELECT current_user")) == "wordlings_member"
            assert not conn.scalar(
                text(
                    "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=current_user"
                )
            )
            assert not conn.scalar(
                text("SELECT has_column_privilege('users','role','UPDATE')")
            )
            assert not conn.scalar(
                text("SELECT has_column_privilege('users','password_hash','SELECT')")
            )
            assert conn.scalar(text("SELECT count(*) FROM private_stories")) == 0
            conn.execute(
                text("SELECT set_config('app.viewer_id',:id,true)"), {"id": str(uid)}
            )
            assert conn.execute(
                text("SELECT user_id FROM private_stories")
            ).scalars().all() == [uid]
            assert (
                conn.execute(
                    text("DELETE FROM private_stories WHERE user_id=:other"),
                    {"other": other},
                ).rowcount
                == 0
            )
        assert conn.scalar(text("SELECT count(*) FROM private_stories")) == 0
        conn.rollback()
        with pytest.raises(ProgrammingError), conn.begin():
            conn.execute(
                text("SELECT set_config('app.viewer_id',:id,true)"), {"id": str(uid)}
            )
            conn.execute(
                text(
                    "INSERT INTO private_stories(user_id,definition_id,story) VALUES(:other,:meaning,'forged')"
                ),
                {"other": other, "meaning": key(15)},
            )
    assert bob.get(A).json["story"] == "Bob's story"


def test_rate_limit_and_secure_cookie(app):
    app.config.update(AUTH_ATTEMPTS_PER_MINUTE=1, SESSION_COOKIE_SECURE=True)
    client = app.test_client()
    assert "Secure" in client.get(ME).headers["Set-Cookie"]
    payload = {"username": "DemoEditor", "password": SECRET}
    assert send(client, LOGIN, payload).status_code == 401
    assert send(client, LOGIN, payload).status_code == 429


def test_archive_and_pagination_do_not_reveal_removed_text(owner, create_member):
    writer, _, uid = create_member()
    other, _, _ = create_member()
    term = uuid4()
    ids = [uuid4() for _ in range(26)]
    try:
        with owner.begin() as conn:
            conn.execute(
                text("""INSERT INTO terms(id,language_tag,normalized_text)
               VALUES (:id,'en',:spelling)"""),
                {"id": term, "spelling": str(term)},
            )
            conn.execute(
                text("""
               INSERT INTO definitions(id,term_id,author_id,reviewer_id,reviewed_at,
                   display_text,body,status)
               VALUES (:id,:term,:author,:reviewer,now(),'Temporary spelling',
                   'Former public text','approved')
            """),
                [
                    {
                        "id": i,
                        "term": term,
                        "author": uid,
                        "reviewer": key("DemoEditor"),
                    }
                    for i in ids
                ],
            )
            conn.execute(
                text("""INSERT INTO private_stories(user_id,definition_id,story)
                 VALUES(:writer,:id,'Saved note')"""),
                [{"writer": uid, "id": i} for i in ids],
            )
            conn.execute(
                text("""UPDATE definitions SET status='removed', review_note='Test withdrawal'
                 WHERE id=:id"""),
                {"id": ids[0]},
            )
        path = STORY + str(ids[0])
        assert writer.get(path).json["display_text"] is None
        assert writer.get(path).json["body"] is None
        assert writer.get(path).json["story"] == "Saved note"
        assert other.get(path).status_code == 404
        assert write(writer, "Updated note", path).status_code == 200
        first = writer.get(WORDS).json
        assert len(first["items"]) == 25 and first["next_cursor"]
        assert first["items"][0]["story"] == "Updated note"
        assert first["items"][0]["body"] is None
        last = writer.get(WORDS, query_string={"cursor": first["next_cursor"]}).json
        assert last["next_cursor"] is None
        assert {r["definition_id"] for r in first["items"] + last["items"]} == set(
            map(str, ids)
        )
        assert send(writer, path, method="DELETE").status_code == 204
        assert writer.get(path).status_code == 404
    finally:
        with owner.begin() as conn:
            conn.execute(
                text("DELETE FROM private_stories WHERE user_id=:uid"), {"uid": uid}
            )
            conn.execute(
                text("DELETE FROM definitions WHERE term_id=:term"), {"term": term}
            )
            conn.execute(text("DELETE FROM terms WHERE id=:term"), {"term": term})
