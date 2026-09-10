import asyncio
import logging

from tracker.scheduler import bot, start_scheduler
from shared.database import engine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("tracker")


async def main():
    logger.info("Starting Ticket Tracking Background Worker Process...")
    try:
        await start_scheduler()
    finally:
        try:
            await bot.session.close()
        finally:
            await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Ticket Tracking Background Worker stopped.")
    except Exception:
        logger.exception("Background worker stopped unexpectedly")
        raise
