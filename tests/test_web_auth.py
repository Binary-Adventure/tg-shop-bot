import json
from datetime import datetime, timedelta, timezone

from bot.web import auth

TOKEN = "123456:TEST-token"
NOW = 1_800_000_000


def signed(user_id=5, auth_date=NOW, token=TOKEN):
    user = json.dumps({"id": user_id, "first_name": "Милат"}, ensure_ascii=False, separators=(",", ":"))
    return auth.sign_init_data({"auth_date": str(auth_date), "user": user, "query_id": "AA"}, token)


def test_valid_init_data_returns_the_user():
    from urllib.parse import quote

    raw = signed()
    # the browser sends it percent-encoded, the server must cope with that
    encoded = "&".join(f"{k}={quote(v, safe='')}" for k, v in (p.split("=", 1) for p in raw.split("&")))
    assert auth.verify_init_data(encoded, TOKEN, NOW)["id"] == 5


def test_wrong_token_or_tampered_field_is_rejected():
    assert auth.verify_init_data(signed(), "999:other", NOW) is None
    assert auth.verify_init_data(signed().replace('"id":5', '"id":6'), TOKEN, NOW) is None


def test_missing_hash_garbage_and_empty_token_are_rejected():
    assert auth.verify_init_data("", TOKEN, NOW) is None
    assert auth.verify_init_data("not a query", TOKEN, NOW) is None
    assert auth.verify_init_data(signed().rsplit("&hash=", 1)[0], TOKEN, NOW) is None
    assert auth.verify_init_data(signed(token=""), "", NOW) is None


def test_stale_and_future_init_data_are_rejected():
    assert auth.verify_init_data(signed(auth_date=NOW - 90_000), TOKEN, NOW) is None
    assert auth.verify_init_data(signed(auth_date=NOW + 3600), TOKEN, NOW) is None


def test_login_token_works_once(conn):
    token = auth.issue_login_token(conn, 692369849)
    assert auth.redeem_login_token(conn, token) == 692369849
    assert auth.redeem_login_token(conn, token) is None


def test_login_token_expires_and_unknown_is_refused(conn):
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    token = auth.issue_login_token(conn, 1, now=now)
    assert auth.redeem_login_token(conn, token, now=now + timedelta(minutes=11)) is None
    assert auth.redeem_login_token(conn, "nope") is None


def test_database_holds_only_the_hash(conn):
    token = auth.issue_login_token(conn, 1)
    stored = conn.execute("SELECT token_hash FROM web_tokens").fetchone()[0]
    assert token not in stored and len(stored) == 64
