import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiogram import Dispatcher

import fakes
from bot.commands import set_commands
from bot.config import Config
from bot.main import create_dispatcher, on_error, run
from fakes import FakeBot, bad_request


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


def test_set_commands_shows_admin_only_to_admins():
    bot = FakeBot()
    asyncio.run(set_commands(bot, fakes.make_config(admin_ids=(111, 222))))
    by_scope = {getattr(scope, "chat_id", None): names for names, scope in bot.commands}
    assert by_scope == {None: ["start"], 111: ["start", "admin"], 222: ["start", "admin"]}


def test_set_commands_survives_an_admin_who_never_wrote_to_the_bot():
    bot = FakeBot(fail={111: bad_request()})
    asyncio.run(set_commands(bot, fakes.make_config(admin_ids=(111, 222))))
    by_scope = {getattr(scope, "chat_id", None): names for names, scope in bot.commands}
    assert by_scope == {None: ["start"], 222: ["start", "admin"]}


def test_run_registers_the_command_menu_before_polling(monkeypatch, tmp_path):
    calls = []
    config = Config("123:test", frozenset({1}), tmp_path / "shop.db", "Пиццерия", "Europe/Moscow")

    async def fake_set_commands(bot, cfg):
        calls.append("commands")

    async def fake_polling(self, bot, **kwargs):
        calls.append("polling")

    monkeypatch.setattr("bot.main.load_config", lambda: config)
    monkeypatch.setattr("bot.main.set_commands", fake_set_commands)
    # routers are module-level singletons and aiogram allows one parent per router,
    # so a second create_dispatcher() in one process would fail
    monkeypatch.setattr("bot.main.create_dispatcher", lambda cfg: Dispatcher())
    monkeypatch.setattr(Dispatcher, "start_polling", fake_polling)
    asyncio.run(run())
    assert calls == ["commands", "polling"]


def test_error_handler_answers_the_callback_instead_of_leaving_it_hanging():
    answers = []

    class Query:
        async def answer(self, text=None, show_alert=False):
            answers.append((text, show_alert))

    event = SimpleNamespace(exception=RuntimeError("boom"), update=SimpleNamespace(callback_query=Query(), message=None))
    assert asyncio.run(on_error(event)) is True
    assert answers == [("Что-то пошло не так. Попробуйте ещё раз.", True)]


def test_run_stops_without_a_token(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "")
    with pytest.raises(SystemExit):
        asyncio.run(run())
