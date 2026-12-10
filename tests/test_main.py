import asyncio
from pathlib import Path

import pytest

from bot.config import Config
from bot.main import create_dispatcher, run


def make_config() -> Config:
    return Config(
        bot_token="123:test",
        admin_ids=frozenset({1}),
        db_path=Path("data/shop.db"),
        shop_name="Пиццерия",
        tz="Europe/Moscow",
    )


def test_dispatcher_wires_the_start_router():
    dispatcher = create_dispatcher(make_config())
    names = [router.name for router in dispatcher.sub_routers]
    assert "start" in names


def test_run_stops_without_a_token(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "")
    with pytest.raises(SystemExit):
        asyncio.run(run())
