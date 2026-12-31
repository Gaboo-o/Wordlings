"""Cookie authentication, revocable sessions and a separate member connection."""

import hashlib
import hmac
import secrets
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID

from flask import current_app, request, session
from flask.views import MethodView
from flask_login import LoginManager, UserMixin, current_user, login_user, logout_user
from flask_smorest import Blueprint, abort
from flask_wtf.csrf import CSRFError, CSRFProtect, generate_csrf
from marshmallow import RAISE, Schema, fields, validate
from sqlalchemy import create_engine, text
from werkzeug.security import check_password_hash, generate_password_hash

from .hosting import client_address

auth = Blueprint(
    "auth", __name__, url_prefix="/api/auth", description="Session management"
)
login = LoginManager()
csrf = CSRFProtect()


@dataclass
class Viewer(UserMixin):
    id: UUID
    username: str
    role: str
    token: str

    def get_id(self):
        # Flask-Login persists only this opaque token in the signed cookie.
        return self.token


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def configure(app):
    login.init_app(app)
    csrf.init_app(app)
    url = app.config["MEMBER_DATABASE_URL"]
    if url:
        app.extensions["members"] = create_engine(
            url, pool_pre_ping=True, hide_parameters=True
        )

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return {"message": "Session changed. Please try again.", "code": 400}, 400

    @app.before_request
    def reject_identity_fields():
        if request.path.startswith(
            (
                "/api/auth/",
                "/api/me/",
                "/api/moderation/",
                "/api/definitions",
                "/api/search/",
            )
        ) and any(
            name in request.args for name in ("user_id", "writer", "owner_id", "role")
        ):
            abort(422, message="Identity comes from the signed-in account.")

    @app.after_request
    def no_store(response):
        if request.path.startswith(
            (
                "/api/auth/",
                "/api/me/",
                "/api/moderation/",
                "/api/definitions",
                "/api/search/",
            )
        ):
            response.headers["Cache-Control"] = "private, no-store"
            response.vary.add("Cookie")
        return response


def engine():
    if "members" not in current_app.extensions:
        abort(503, message="Accounts are unavailable.")
    return current_app.extensions["members"]


@login.user_loader
def restore(token):
    with engine().connect() as conn:
        row = (
            conn.execute(
                text("""
            SELECT u.id,u.username,u.role FROM web_sessions s
            JOIN users u ON u.id=s.user_id
            WHERE s.token_hash=:hash AND s.expires_at>now()
        """),
                {"hash": digest(token)},
            )
            .mappings()
            .one_or_none()
        )
    return Viewer(**row, token=token) if row else None


@contextmanager
def as_writer():
    if not current_user.is_authenticated:
        abort(401, message="Sign in to continue.")
    with engine().begin() as conn:
        # Scope the identity to this transaction even on a pooled connection.
        conn.execute(
            text("SELECT set_config('app.viewer_id', :viewer, true)"),
            {"viewer": str(current_user.id)},
        )
        yield conn


class Credentials(Schema):
    username = fields.String(
        required=True, validate=validate.Regexp(r"^[A-Za-z0-9_]{3,32}\Z")
    )
    password = fields.String(
        required=True, load_only=True, validate=validate.Length(min=1, max=128)
    )


class Profile(Schema):
    username = fields.String(required=True)
    role = fields.String(required=True)


class Identity(Schema):
    user = fields.Nested(Profile, required=True, allow_none=True)
    csrf_token = fields.String(required=True)


def identity():
    return {
        "user": current_user if current_user.is_authenticated else None,
        "csrf_token": generate_csrf(),
    }


def consume_attempt(scope, limit):
    # Share a one-minute attempt budget between workers. Store no raw addresses.
    key = hmac.new(
        current_app.secret_key.encode(),
        (scope + "/" + client_address()).encode(),
        hashlib.sha256,
    ).hexdigest()
    with engine().begin() as conn:
        conn.execute(
            text(
                "DELETE FROM auth_limits WHERE window_start < now()-interval '2 minutes'"
            )
        )
        attempts = conn.scalar(
            text("""
            INSERT INTO auth_limits AS a (client_key,window_start,attempts)
            VALUES (:client,date_trunc('minute',now()),1)
            ON CONFLICT (client_key) DO UPDATE SET
              attempts = CASE WHEN a.window_start=excluded.window_start THEN a.attempts+1 ELSE 1 END,
              window_start=excluded.window_start
            RETURNING attempts
        """),
            {"client": key},
        )
    return attempts <= limit


def throttle():
    if not consume_attempt("auth", current_app.config["AUTH_ATTEMPTS_PER_MINUTE"]):
        abort(429, message="Too many attempts. Try again in a minute.")


def authenticate(credentials, *, register):
    if current_user.is_authenticated:
        abort(409, message="Sign out before changing accounts.")
    throttle()
    password = credentials["password"]
    name = credentials["username"]
    if "\x00" in password or (register and len(password.strip()) < 15):
        abort(422, message="Use a passphrase of at least 15 characters.")

    if register:
        hashed = generate_password_hash(password, method="scrypt:32768:8:3")
    else:
        with engine().connect() as conn:
            row = (
                conn.execute(
                    text("SELECT * FROM login_candidate(:name)"), {"name": name}
                )
                .mappings()
                .one_or_none()
            )
        # Spend a comparable amount of work for an unknown or disabled account.
        if row is None:
            generate_password_hash(password, method="scrypt:32768:8:3")
        if row is None or not check_password_hash(row["password_hash"], password):
            abort(401, message="Incorrect username or password.")

    token = secrets.token_urlsafe(32)
    with engine().begin() as conn:
        if register:
            row = (
                conn.execute(
                    text("""
                INSERT INTO users(username,password_hash) VALUES (:name,:hash)
                ON CONFLICT DO NOTHING RETURNING id,username,role
            """),
                    {"name": name, "hash": hashed},
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                abort(409, message="That username is already taken.")
        conn.execute(text("DELETE FROM web_sessions WHERE expires_at<=now()"))
        conn.execute(
            text("""
            INSERT INTO web_sessions(token_hash,user_id,expires_at)
            VALUES (:hash,:user,now()+:duration)
        """),
            {
                "hash": digest(token),
                "user": row["id"],
                "duration": current_app.permanent_session_lifetime,
            },
        )
    session.clear()
    session.permanent = True
    login_user(Viewer(row["id"], row["username"], row["role"], token))
    return identity()


@auth.route("/me")
class Me(MethodView):
    @auth.response(200, Identity)
    def get(self):
        """Get the current viewer and a CSRF token, including for guests."""
        return identity()


@auth.route("/signup")
class Signup(MethodView):
    @auth.arguments(Credentials, unknown=RAISE)
    @auth.response(201, Identity)
    def post(self, credentials):
        """Create a member account and start a new session."""
        return authenticate(credentials, register=True)


@auth.route("/login")
class SignIn(MethodView):
    @auth.arguments(Credentials, unknown=RAISE)
    @auth.response(200, Identity)
    def post(self, credentials):
        """Sign in with a username and passphrase."""
        return authenticate(credentials, register=False)


@auth.route("/logout")
class SignOut(MethodView):
    @auth.response(200, Identity)
    def post(self):
        """Revoke this session and start a guest session."""
        if current_user.is_authenticated:
            with engine().begin() as conn:
                conn.execute(
                    text("DELETE FROM web_sessions WHERE token_hash=:hash"),
                    {"hash": digest(current_user.token)},
                )
        logout_user()
        session.clear()
        return identity()
