"""Setup diagnostics never repeat libpq messages, SQL or credentials."""

from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import OperationalError

from wordlings import neon


@pytest.mark.parametrize(
    "reason, category",
    [
        ("SSL error: certificate verify failed", "TLS certificate"),
        ("could not translate host name", "DNS"),
        ("password authentication failed", "Authentication"),
        ("timeout expired", "5432"),
        ("channel binding required", "Channel binding"),
        ("endpoint is disabled", "endpoint"),
        ("unknown", "Unclassified"),
    ],
)
def test_safe_hint(reason, category):
    secret = "postgresql://owner:never-print-me@example.invalid/db"
    error = OperationalError(secret, {}, Exception(f"{reason} {secret}"))
    hint = neon.connection_hint(error)
    assert category in hint
    assert "never-print-me" not in hint and "example.invalid" not in hint


def test_check_uses_only_select(monkeypatch, capsys):
    uri = "postgresql://owner:pretend@ep-test.us-west-2.aws.neon.tech/neondb"
    monkeypatch.setattr(neon.sys, "argv", ["neon", "check"])
    monkeypatch.setattr(neon.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(neon.getpass, "getpass", lambda _: uri)
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    make_engine = MagicMock()
    monkeypatch.setattr(neon, "create_engine", make_engine)
    provision = MagicMock()
    monkeypatch.setattr(neon, "provision", provision)
    conn = make_engine.return_value.connect.return_value.__enter__.return_value
    conn.scalar.return_value = 1
    neon.main()
    provision.assert_not_called()
    assert make_engine.call_args.args[0].query["sslmode"] == "verify-full"
    conn.scalar.assert_called_once()
    assert str(conn.scalar.call_args.args[0]) == "SELECT 1"
    output = capsys.readouterr().out
    assert "OK Neon owner connection" in output and "pretend" not in output
