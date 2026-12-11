import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import ErrorEvent

from bot import reminders, texts
from bot.commands import set_commands
from bot.config import Config, load_config
from bot.db.demo import seed_demo_catalogue
from bot.db.migrate import connect, migrate
from bot.handlers import routers

log = logging.getLogger(__name__)


def create_bot(token: str) -> Bot:
    """Every text in texts.py is Telegram HTML, so HTML is the bot-wide default and handlers pass no parse_mode."""
    return Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


async def on_error(event: ErrorEvent) -> bool:
    """A failing handler must not leave the user with a hanging button."""
    exc = event.exception
    update = event.update
    unchanged = isinstance(exc, TelegramBadRequest) and "message is not modified" in str(exc)
    if not unchanged:
        log.error("handler failed", exc_info=exc)
    try:
        if update.callback_query:
            if unchanged:
                await update.callback_query.answer()
            else:
                await update.callback_query.answer(texts.ERROR_GENERIC, show_alert=True)
        elif update.message and not unchanged:
            await update.message.answer(texts.ERROR_GENERIC)
    except TelegramAPIError:
        log.warning("could not report the error to the user")
    return True


def create_dispatcher(config: Config) -> Dispatcher:
    dispatcher = Dispatcher()
    for router in routers:
        dispatcher.include_router(router)
    dispatcher.errors.register(on_error)
    dispatcher["config"] = config
    return dispatcher


async def run(demo: str | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config()
    if not config.bot_token:
        raise SystemExit("BOT_TOKEN is not set, copy .env.example to .env")

    conn = connect(config.db_path)
    migrate(conn)
    if demo:
        seeded = seed_demo_catalogue(conn, demo, with_extras=True)
        log.info("demo catalogue: %s products inserted", seeded)

    bot = create_bot(config.bot_token)
    dispatcher = create_dispatcher(config)
    dispatcher["conn"] = conn
    background = [asyncio.create_task(reminders.loop(bot, conn, config))]
    if config.webapp_url:
        background.append(asyncio.create_task(serve_web(conn, config, bot)))
    try:
        await set_commands(bot, config)
        await dispatcher.start_polling(bot)
    finally:
        for task in background:
            task.cancel()
        await asyncio.gather(*background, return_exceptions=True)
        await bot.session.close()
        conn.close()


async def serve_web(conn, config: Config, bot: Bot) -> None:
    """The Mini App and the panel share the bot's event loop and its SQLite connection: one process, one writer."""
    import uvicorn

    from bot.web.app import create_app

    server = uvicorn.Server(
        uvicorn.Config(create_app(conn, config, bot), host="127.0.0.1", port=config.web_port, log_level="warning")
    )
    server.install_signal_handlers = lambda: None  # aiogram owns Ctrl+C
    await server.serve()


def main() -> None:
    asyncio.run(run())
