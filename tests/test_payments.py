import pytest

from bot import payments


def test_stars_round_up_and_never_zero_for_a_positive_total():
    assert payments.stars_for(45900, 150) == 306
    assert payments.stars_for(45901, 150) == 307
    assert payments.stars_for(1, 150) == 1
    assert payments.stars_for(0, 150) == 0


def test_payload_round_trip_and_garbage():
    assert payments.order_id_from_payload(payments.payload(42)) == 42
    for raw in ("", "order:", "order:x", "cart:5", "order:-3"):
        assert payments.order_id_from_payload(raw) is None


def test_card_invoice_keeps_the_total_to_the_kopeck_with_a_discount_line():
    lines = [("Пепперони × 2", 109800), ("Доставка", 15000), ("Скидка", -10000)]
    kwargs = payments.invoice_kwargs("card", 7, "Пиццерия", lines, 150, provider_token="381764678:TEST:1")
    assert kwargs["currency"] == "RUB"
    assert sum(price.amount for price in kwargs["prices"]) == 114800
    assert kwargs["payload"] == "order:7"


def test_stars_invoice_is_one_line_in_xtr_without_provider_token():
    kwargs = payments.invoice_kwargs("stars", 7, "Пиццерия", [("Пицца", 45900)], 150)
    assert kwargs["currency"] == "XTR"
    assert kwargs["provider_token"] == ""
    assert [price.amount for price in kwargs["prices"]] == [306]


def test_card_without_a_provider_token_is_refused_not_sent():
    with pytest.raises(ValueError):
        payments.invoice_kwargs("card", 7, "Пиццерия", [("Пицца", 45900)], 150)


def test_unknown_method_is_refused():
    with pytest.raises(ValueError):
        payments.invoice_kwargs("cod", 7, "Пиццерия", [("Пицца", 45900)], 150)


def test_titles_respect_telegram_limits():
    kwargs = payments.invoice_kwargs("stars", 123456, "М" * 400, [("Пицца", 45900)], 150)
    assert len(kwargs["title"]) <= 32 and len(kwargs["description"]) <= 255


def test_amount_matches_checks_stars_and_card_separately():
    assert payments.amount_matches("card", 45900, 45900, 150)
    assert not payments.amount_matches("card", 45900, 45800, 150)
    assert payments.amount_matches("stars", 45900, 306, 150)
    assert not payments.amount_matches("stars", 45900, 305, 150)
