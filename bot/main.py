import asyncio
import logging

from aiogram import Bot, Dispatcher

from bot.config import Config, load_config
from bot.db.demo import seed_demo_catalogue
from bot.db.migrate import connect, migrate
from bot.handlers import routers

log = logging.getLogger(__name__)


def create_dispatcher(config: Config) -> Dispatcher:
    dispatcher = Dispatcher()
    for router in routers:
        dispatcher.include_router(router)
    dispatcher["config"] = config
    return dispatcher


async def run(demo: bool = False) -> None:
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
        seeded = seed_demo_catalogue(conn)
        log.info("demo catalogue: %s products inserted", seeded)

    bot = Bot(config.bot_token)
    dispatcher = create_dispatcher(config)
    dispatcher["conn"] = conn
    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()
        conn.close()


def main() -> None:
    asyncio.run(run())
