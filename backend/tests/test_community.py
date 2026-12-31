from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import text

from wordlings.fixtures import key

from .helpers import send

DEFS = "/api/definitions"
MY = "/api/me/words"
SAVED = "/api/me/bookmarks"
PENDING = "/api/moderation/pending"
DECIDE = "/api/moderation/definitions/"
PRIVATE = "/api/me/stories/"
FIRST = str(key(1))


def proposal(**kwargs):
    return {
        "display_text": "Café d’école " + uuid4().hex[:8],
        "body": "Our family breakfast ritual",
        "language_tag": "fr",
        "example": "Are you coming to breakfast?",
        "story": "A private story about an invisible teapot",
        **kwargs,
    }


def submit(user, data):
    r = send(user, DEFS, data)
    assert r.status_code == 201 and r.json["status"] == "pending"
    return r.json["definition_id"]


def review(user, ident, decision="approve", reason=""):
    return send(user, DECIDE + ident, {"decision": decision, "reason": reason}, "PATCH")


def test_assign_and_remove_moderator_from_owner_console(create_member, owner):
    from wordlings import create_app, db

    user, name, _ = create_member()
    admin = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": owner.url})
    console = admin.test_cli_runner()
    assert user.get(PENDING).status_code == 403
    assert console.invoke(args=["set-moderator", name]).exit_code == 0
    assert user.get(PENDING).status_code == 200
    assert console.invoke(args=["set-moderator", "--remove", name]).exit_code == 0
    assert user.get(PENDING).status_code == 403
    with admin.app_context():
        db.engine.dispose()


def test_private_story_never_reaches_review_or_approved_results(create_member, app):
    author, _, _ = create_member()
    mod, _, _ = create_member(True)
    guest = app.test_client()
    data = proposal()
    ident = submit(author, data)
    direct = DEFS + "/" + ident
    assert guest.get(direct).status_code == 404
    assert guest.get("/meaning/" + ident).status_code == 404
    assert (
        guest.get("/api/terms", query_string={"q": data["display_text"]}).json["items"]
        == []
    )
    mine = author.get(MY).json["items"][0]
    assert mine["story"] == data["story"] and mine["status"] == "pending"
    assert author.get(PENDING).status_code == 403
    assert review(author, ident).status_code == 403
    r = mod.get(PENDING)
    assert data["story"] not in r.text
    row = next(x for x in r.json["items"] if x["definition_id"] == ident)
    assert set(row) == {
        "definition_id",
        "display_text",
        "body",
        "examples",
        "language_tag",
    }
    assert row["examples"] == [data["example"]]
    assert mod.get(PRIVATE + ident).status_code == 404
    assert review(mod, ident).json["status"] == "approved"
    assert ident not in mod.get(PENDING).text
    published = guest.get(direct)
    assert published.status_code == 200 and published.json["body"] == data["body"]
    assert data["story"] not in published.text
    assert author.get(PRIVATE + ident).json["story"] == data["story"]
    assert mod.get(PRIVATE + ident).json["story"] is None
    assert (
        ident in guest.get("/api/terms", query_string={"q": data["display_text"]}).text
    )


def test_self_review_rejection_and_feedback(create_member):
    author, _, _ = create_member(True)
    other, _, _ = create_member(True)
    ident = submit(author, proposal(story=""))
    assert ident not in author.get(PENDING).text
    assert review(author, ident).status_code == 403
    assert review(other, ident, "reject", "  ").status_code == 422
    assert (
        review(other, ident, "reject", "Clarify the phrase").json["status"]
        == "rejected"
    )
    assert review(other, ident).status_code == 409
    item = author.get(MY).json["items"][0]
    assert item["feedback"] == "Clarify the phrase" and item["status"] == "rejected"
    assert author.get(DEFS + "/" + ident).status_code == 404
    assert other.get(PRIVATE + ident).status_code == 404
    assert (
        send(author, PRIVATE + ident, {"story": "My own memory"}, "PUT").status_code
        == 200
    )


def test_two_reviewers_only_one_wins(create_member):
    author, _, _ = create_member()
    reviewers = [create_member(True)[0] for _ in range(2)]
    ident = submit(author, proposal())
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda c: review(c, ident), reviewers))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert (
        next(r for r in responses if r.status_code == 409).json["message"]
        == "Already reviewed."
    )


def test_existing_spelling_is_reused_but_language_and_meaning_are_distinct(
    create_member,
):
    author, _, _ = create_member()
    mod, _, _ = create_member(True)
    params = {"display_text": "Doorway—TAX", "language_tag": "EN"}
    matched = author.get(DEFS + "/matches", query_string=params).json
    assert len(matched) == 2 and matched[0]["term_id"] == matched[1]["term_id"]
    duplicate = proposal(**params, body=matched[0]["body"].upper())
    assert send(author, DEFS, duplicate).status_code == 409
    new = proposal(**params)
    ident = submit(author, new)
    assert send(author, DEFS, new).status_code == 409
    assert review(mod, ident).status_code == 200
    assert author.get(DEFS + "/" + ident).json["term_id"] == matched[0]["term_id"]
    other = submit(author, {**new, "language_tag": "pt"})
    assert review(mod, other).status_code == 200
    assert author.get(DEFS + "/" + other).json["term_id"] != matched[0]["term_id"]


def test_submission_is_atomic_on_story_failure(create_member, owner):
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError

    author, _, uid = create_member()
    data = proposal()
    eng = author.application.extensions["members"]

    def simulate(conn, cursor, statement, params, ctx, many):
        if "INSERT INTO private_stories" in statement:
            raise SQLAlchemyError("forced story write failure")

    event.listen(eng, "before_cursor_execute", simulate)
    try:
        assert send(author, DEFS, data).status_code == 503
    finally:
        event.remove(eng, "before_cursor_execute", simulate)
    with owner.connect() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM definitions WHERE author_id=:id"), {"id": uid}
        )
        assert not conn.scalar(
            text("SELECT count(*) FROM terms WHERE normalized_text=:word"),
            {"word": data["display_text"].lower()},
        )
    assert submit(author, data)


def test_permissions_and_validation(app, create_member):
    guest = app.test_client()
    assert send(guest, DEFS, proposal()).status_code == 401
    assert guest.get(PENDING).status_code == guest.get(SAVED).status_code == 401
    author, _, _ = create_member()
    assert author.post(DEFS, json=proposal()).status_code == 400
    for field in (
        {"author_id": str(uuid4())},
        {"status": "approved"},
        {"body": " "},
        {"language_tag": ""},
        {"display_text": "—"},
        {"story": "s" * 1501},
        {"example": "a" * 401},
    ):
        assert send(author, DEFS, proposal(**field)).status_code == 422
    assert author.get(MY).json["items"] == []


@pytest.mark.parametrize("action", ["usage", "vote", "bookmark"])
def test_idempotent_per_person_actions(action, create_member, app):
    writer, _, _ = create_member()
    second, _, _ = create_member()
    guest = app.test_client()
    url = DEFS + "/" + FIRST + "/" + action
    state = "/api/me/definitions/" + FIRST
    assert send(guest, url, method="PUT").status_code == 401
    assert send(writer, url, {"user_id": str(uuid4())}, method="PUT").status_code == 422
    assert (
        send(writer, DEFS + "/" + str(key(18)) + "/" + action, method="PUT").status_code
        == 404
    )
    start = guest.get(DEFS + "/" + FIRST).json
    for _ in range(2):
        assert send(writer, url, method="PUT").json[action]
    assert writer.get(state).json[action] and not second.get(state).json[action]
    assert (
        not guest.get(state).json[action]
        and guest.get(state).json["csrf_token"] is None
    )
    assert (FIRST in writer.get(SAVED).text) == (action == "bookmark")
    assert (FIRST in writer.get(MY).text) == (action == "usage")
    assert FIRST not in second.get(SAVED).text
    for account in (writer, second, guest):
        row = account.get(DEFS + "/" + FIRST).json
        assert row["usage_count"] == start["usage_count"] + (action == "usage")
        assert row["helpful_count"] == start["helpful_count"] + (action == "vote")
    for _ in range(2):
        assert not send(writer, url, method="DELETE").json[action]
    assert guest.get(DEFS + "/" + FIRST).json == start


def test_independent_actions_and_story(create_member):
    c, _, _ = create_member()
    assert send(c, PRIVATE + FIRST, {"story": "Mum's tale"}, "PUT").status_code == 200
    for action in ("usage", "bookmark", "vote"):
        send(c, DEFS + "/" + FIRST + "/" + action, method="PUT")
    assert len(c.get(MY).json["items"]) == 1
    state = send(c, DEFS + "/" + FIRST + "/usage", method="DELETE").json
    assert state["vote"] and state["bookmark"] and not state["usage"]
    assert c.get(MY).json["items"][0]["story"] == "Mum's tale"
