"""Who is calling the web side: a Mini App user (signed initData) or an admin (one-time link).

initData is verified exactly as the Telegram docs describe: HMAC-SHA256 over the sorted key=value lines, with a key
derived from the bot token. Nothing from the client is trusted before the signature matches.
"""

import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl

INIT_DATA_MAX_AGE = 24 * 3600
LINK_TTL = timedelta(minutes=10)
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def verify_init_data(init_data: str, bot_token: str, now: float, max_age: int = INIT_DATA_MAX_AGE) -> dict | None:
    """The Telegram user dict if the signature is valid and fresh, otherwise None."""
    try:
        fields = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        return None
    received = fields.pop("hash", "")
    if not received or not bot_token:
        return None
    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        return None
    try:
        issued = int(fields["auth_date"])
        user = json.loads(fields["user"])
        user_id = int(user["id"])
    except (KeyError, ValueError, TypeError):
        return None
    if now - issued > max_age or issued - now > 300:
        return None
    return {**user, "id": user_id}


def sign_init_data(fields: dict, bot_token: str) -> str:
    """The inverse of verify_init_data. Used by tests and by the demo page, never by the server for real users."""
    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    digest = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return "&".join(f"{key}={value}" for key, value in {**fields, "hash": digest}.items())


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_login_token(conn: sqlite3.Connection, tg_id: int, now: datetime | None = None) -> str:
    """A one-time token for the admin web panel. Only its hash is stored, so a copy of the database cannot log in."""
    now = now or datetime.now(timezone.utc)
    token = secrets.token_urlsafe(24)
    with conn:
        conn.execute("DELETE FROM web_tokens WHERE expires_at < ?", (now.strftime(TIME_FORMAT),))
        conn.execute(
            "INSERT INTO web_tokens (token_hash, tg_id, expires_at) VALUES (?, ?, ?)",
            (_hash(token), tg_id, (now + LINK_TTL).strftime(TIME_FORMAT)),
        )
    return token


def redeem_login_token(conn: sqlite3.Connection, token: str, now: datetime | None = None) -> int | None:
    """The admin's tg id if the token is known, unused and not expired. The token dies on first use."""
    now = now or datetime.now(timezone.utc)
    with conn:
        cursor = conn.execute(
            "UPDATE web_tokens SET used = 1 WHERE token_hash = ? AND used = 0 AND expires_at >= ?",
            (_hash(token), now.strftime(TIME_FORMAT)),
        )
        if cursor.rowcount != 1:
            return None
        row = conn.execute("SELECT tg_id FROM web_tokens WHERE token_hash = ?", (_hash(token),)).fetchone()
    return row["tg_id"]
