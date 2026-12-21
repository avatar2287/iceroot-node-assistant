import asyncio
import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties

from .api import IceRootAPI
from .bot import build_dispatcher
from .config import Settings
from .db import Database
from .monitor import Monitor


async def run() -> None:
    settings = Settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    db = Database(settings.database_path)
    await db.connect()
    api = IceRootAPI(str(settings.iceroot_api_base), settings.iceroot_network)
    bot = Bot(
        settings.bot_token, default=DefaultBotProperties(link_preview_is_disabled=True)
    )
    dispatcher = build_dispatcher(api, db, settings)
    monitor = Monitor(bot, api, db, settings.poll_interval_seconds)
    task = asyncio.create_task(monitor.run())
    try:
        await dispatcher.start_polling(
            bot, allowed_updates=dispatcher.resolve_used_update_types()
        )
    finally:
        await monitor.stop()
        await task
        await api.close()
        await bot.session.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
