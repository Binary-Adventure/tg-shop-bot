"""Test doubles: no network, no real Telegram objects."""

import asyncio
import inspect
from pathlib import Path

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import SendMessage

from bot.config import Config


class FakeUser:
    def __init__(self, user_id=1, username="milat", first_name="Милат"):
        self.id = user_id
        self.username = username
        self.first_name = first_name


class FakeContact:
    def __init__(self, phone_number="+79123456789"):
        self.phone_number = phone_number


class FakePhoto:
    def __init__(self, file_id):
        self.file_id = file_id


class FakeMessage:
    """photo: what the message itself carries (an incoming photo, or the photo card a button sits on)."""

    def __init__(self, text=None, contact=None, user=None, photo=None):
        self.text = text
        self.contact = contact
        self.photo = photo
        self.from_user = user or FakeUser()
        self.answers = []
        self.photos = []  # (file_id, caption) of every photo sent or swapped in
        self.deleted = False

    async def answer(self, text, reply_markup=None, **kwargs):
        self.answers.append((text, reply_markup))
        return self

    async def edit_text(self, text, reply_markup=None, **kwargs):
        self.answers.append((text, reply_markup))
        return self

    async def answer_photo(self, photo, caption=None, reply_markup=None, **kwargs):
        self.answers.append((caption, reply_markup))
        self.photos.append((photo, caption))
        return self

    async def edit_media(self, media, reply_markup=None, **kwargs):
        self.answers.append((media.caption, reply_markup))
        self.photos.append((media.media, media.caption))
        return self

    async def delete(self):
        self.deleted = True

    @property
    def last_text(self):
        return self.answers[-1][0] if self.answers else None

    @property
    def last_markup(self):
        return self.answers[-1][1] if self.answers else None


class FakeCallback:
    def __init__(self, data, message=None, user=None):
        self.data = data
        self.message = message or FakeMessage(user=user)
        self.from_user = user or self.message.from_user
        self.alerts = []

    async def answer(self, text=None, show_alert=False):
        self.alerts.append((text, show_alert))


def forbidden() -> TelegramForbiddenError:
    return TelegramForbiddenError(SendMessage(chat_id=1, text="x"), "Forbidden: bot was blocked by the user")


def bad_request() -> TelegramBadRequest:
    return TelegramBadRequest(SendMessage(chat_id=1, text="x"), "Bad Request: chat not found")


class FakeBot:
    """fail: {chat_id: exception} raised by send_message and by the chat-scoped set_my_commands."""

    def __init__(self, fail=None):
        self.sent = []
        self.markups = []
        self.commands = []  # (command names, scope)
        self.fail = fail or {}

    async def send_message(self, chat_id, text, **kwargs):
        if chat_id in self.fail:
            raise self.fail[chat_id]
        self.sent.append((chat_id, text))
        self.markups.append(kwargs.get("reply_markup"))

    async def set_my_commands(self, commands, scope=None, **kwargs):
        chat_id = getattr(scope, "chat_id", None)
        if chat_id in self.fail:
            raise self.fail[chat_id]
        self.commands.append(([command.command for command in commands], scope))


def make_state() -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=1, user_id=1))


def make_config(admin_ids=(111, 222)) -> Config:
    return Config(
        bot_token="123:test",
        admin_ids=frozenset(admin_ids),
        db_path=Path("data/shop.db"),
        shop_name="Пиццерия",
        tz="Europe/Moscow",
    )


def invoke(handler, **available):
    """Call a handler with only the arguments it declares, so tests do not care about the signature."""
    params = list(inspect.signature(handler).parameters)
    missing = [name for name in params if name not in available]
    if missing:
        raise AssertionError(f"тест не передал аргументы: {missing}")
    asyncio.run(handler(**{name: available[name] for name in params}))


def buttons(markup):
    return [button for row in markup.inline_keyboard for button in row]
