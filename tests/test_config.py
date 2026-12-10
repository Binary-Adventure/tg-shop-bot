from bot.config import Config, load_config, parse_admin_ids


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
