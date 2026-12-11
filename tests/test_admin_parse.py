from datetime import datetime, timezone

from bot.admin_parse import parse_option_group, parse_promo
from bot.money import parse_rubles

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def test_parse_rubles_shared_with_the_admin_price_input():
    from bot.handlers.admin import parse_price

    assert parse_price is parse_rubles
    assert parse_rubles("459,50") == 45950 and parse_rubles("0") is None and parse_rubles("abc") is None


def test_percent_and_fixed_promos():
    assert parse_promo("leto10 10%")["kind"] == "percent"
    promo = parse_promo("WELCOME 200 min=1000 uses=50 days=30", NOW)
    assert (promo["kind"], promo["value"], promo["min_order_kop"], promo["max_uses"]) == ("fixed", 20000, 100000, 50)
    assert promo["expires_at"] == "2027-01-10 12:00:00"


def test_bad_promos_are_refused():
    for raw in ("", "ONLY", "AB 10%", "LETO 0%", "LETO 150%", "LETO abc", "LETO 10% days=x", "LETO 10% color=red", "bad-code 10%"):
        assert parse_promo(raw) is None, raw


def test_required_single_group_with_prices():
    group = parse_option_group("Размер*: 30 см, 40 см +100, 50 см +200.5")
    assert group == {
        "title": "Размер",
        "kind": "single",
        "required": True,
        "options": [("30 см", 0), ("40 см", 10000), ("50 см", 20050)],
    }


def test_multi_group_is_optional():
    group = parse_option_group("Добавки+: Сыр +50, Бекон +80")
    assert group["kind"] == "multi" and group["required"] is False
    assert group["options"] == [("Сыр", 5000), ("Бекон", 8000)]


def test_a_name_that_merely_contains_a_plus_sign_is_not_split():
    assert parse_option_group("Соус: Чесночный, Сырный+острый")["options"] == [("Чесночный", 0), ("Сырный+острый", 0)]


def test_bad_groups_are_refused():
    for raw in ("", "Размер", ": 30 см", "Размер*:", "Размер*: , ,"):
        assert parse_option_group(raw) is None, raw


def test_absurd_prices_and_numbers_are_refused_instead_of_overflowing():
    assert parse_rubles("99999999999") is None
    assert parse_rubles("1000000") == 100_000_000
    assert parse_promo("BIG 100 uses=99999999999999999999") is None
    assert parse_promo("BIG 100 days=99999") is None
    assert parse_promo("BIG 100 min=99999999999") is None
