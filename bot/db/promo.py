"""Promo codes and the bonus ledger. Money is integer kopecks everywhere, never float."""

import sqlite3
from datetime import datetime, timezone

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def normalise_code(code: str) -> str:
    return "".join(code.split()).upper()


def create_promo(
    conn: sqlite3.Connection,
    code: str,
    kind: str,
    value: int,
    min_order_kop: int = 0,
    max_uses: int | None = None,
    expires_at: str | None = None,
) -> None:
    if kind == "percent" and not 1 <= value <= 100:
        raise ValueError("percent must be 1..100")
    with conn:
        conn.execute(
            "INSERT INTO promo_codes (code, kind, value, min_order_kop, max_uses, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (normalise_code(code), kind, value, min_order_kop, max_uses, expires_at),
        )


def check_promo(
    conn: sqlite3.Connection, code: str, goods_kop: int, now: datetime | None = None
) -> tuple[int, str | None]:
    """(discount in kopecks, reason of refusal). Reasons: unknown, inactive, expired, used_up, too_small."""
    row = conn.execute("SELECT * FROM promo_codes WHERE code = ?", (normalise_code(code),)).fetchone()
    if row is None:
        return 0, "unknown"
    if not row["is_active"]:
        return 0, "inactive"
    now = now or datetime.now(timezone.utc)
    if row["expires_at"] and row["expires_at"] < now.strftime(TIME_FORMAT):
        return 0, "expired"
    if row["max_uses"] is not None and row["used_count"] >= row["max_uses"]:
        return 0, "used_up"
    if goods_kop < row["min_order_kop"]:
        return 0, "too_small"
    discount = goods_kop * row["value"] // 100 if row["kind"] == "percent" else row["value"]
    return min(discount, goods_kop), None


def consume_promo(conn: sqlite3.Connection, code: str) -> bool:
    """One UPDATE decides, so two orders racing for the last use cannot both win."""
    with conn:
        cursor = conn.execute(
            "UPDATE promo_codes SET used_count = used_count + 1"
            " WHERE code = ? AND is_active = 1 AND (max_uses IS NULL OR used_count < max_uses)",
            (normalise_code(code),),
        )
    return cursor.rowcount == 1


def list_promos(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM promo_codes ORDER BY code").fetchall()


def set_promo_active(conn: sqlite3.Connection, code: str, active: bool) -> None:
    with conn:
        conn.execute("UPDATE promo_codes SET is_active = ? WHERE code = ?", (1 if active else 0, normalise_code(code)))


def bonus_balance(conn: sqlite3.Connection, user_id: int) -> int:
    return conn.execute("SELECT coalesce(sum(delta_kop), 0) FROM bonus_ledger WHERE user_id = ?", (user_id,)).fetchone()[0]


def bonus_add(
    conn: sqlite3.Connection, user_id: int, delta_kop: int, order_id: int | None = None, reason: str = ""
) -> None:
    with conn:
        conn.execute(
            "INSERT INTO bonus_ledger (user_id, delta_kop, order_id, reason) VALUES (?, ?, ?, ?)",
            (user_id, delta_kop, order_id, reason),
        )


def max_bonus_spend(balance_kop: int, goods_after_discount_kop: int, max_share_percent: int = 50) -> int:
    return max(0, min(balance_kop, goods_after_discount_kop * max_share_percent // 100))


def accrual(goods_after_discount_kop: int, percent: int) -> int:
    return max(0, goods_after_discount_kop * percent // 100)


def price_order(goods_kop: int, fee_kop: int, discount_kop: int, bonus_kop: int) -> int:
    if discount_kop + bonus_kop > goods_kop:
        raise ValueError("discount and bonus cannot exceed the goods total")
    return goods_kop + fee_kop - discount_kop - bonus_kop
