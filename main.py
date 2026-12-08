import asyncio, logging, os
import uvicorn
from bot.bot import create_bot
from scheduler.jobs import setup_scheduler
from admin_panel.web import create_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("main")

async def run_bot(bot, dp):
    log.info("Bot started")
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot, allowed_updates=["message", "callback_query", "chat_member"])

async def main():
    bot, dp = create_bot()
    setup_scheduler(bot)
    app = create_app(bot)
    port = int(os.getenv("PORT", "8080"))
    config = uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info")
    server = uvicorn.Server(config)
    await asyncio.gather(run_bot(bot, dp), server.serve())

if __name__ == "__main__":
    asyncio.run(main())
