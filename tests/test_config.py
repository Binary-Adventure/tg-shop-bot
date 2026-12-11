from bot.config import Config, load_config, parse_admin_ids, parse_int, parse_payment_methods


def test_payment_methods_drop_unknown_names_and_default_to_cash():
    assert parse_payment_methods("COD, card ,bitcoin") == frozenset({"cod", "card"})
    assert parse_payment_methods("bitcoin") == frozenset({"cod"})
    assert parse_payment_methods("") == frozenset({"cod"})


def test_parse_int_falls_back_on_garbage_and_clamps():
    assert parse_int("abc", 7) == 7
    assert parse_int("-5", 7) == 0
    assert parse_int("12", 7) == 12


def test_parse_admin_ids_handles_spaces_and_trailing_comma():
    assert parse_admin_ids("111, 222 ,333,") == frozenset({111, 222, 333})


def test_parse_admin_ids_empty_means_nobody():
    assert parse_admin_ids("") == frozenset()


def test_load_config_defaults(monkeypatch):
    for name in ("BOT_TOKEN", "ADMIN_IDS", "DB_PATH", "SHOP_NAME", "TZ"):
        monkeypatch.delenv(name, raising=False)
    config = load_config()
    assert isinstance(config, Config)
    assert config.shop_name == "Магазин"
    assert config.tz == "Europe/Moscow"
    assert config.admin_ids == frozenset()
