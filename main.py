from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    stream=sys.stdout,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from bot.container_manager import ContainerManager, SandboxCapacityError
from bot.opencode_client import OpencodeClient
from bot.telemetry import get_tracer, setup_telemetry
from bot.telegram_handler import (
    cmd_active,
    cmd_commands,
    cmd_help,
    cmd_new,
    cmd_provider,
    cmd_sessions,
    cmd_start,
    cmd_stats,
    cmd_switch,
    handle_message,
    init_db,
)

load_dotenv()

_secret = Path("/run/secrets/tg_token")
if _secret.exists():
    TELEGRAM_BOT_TOKEN = _secret.read_text().strip()
else:
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENCODE_BASE_URL = os.getenv("OPENCODE_BASE_URL", "http://127.0.0.1:4096")
OPENCODE_DIRECTORY = os.getenv("OPENCODE_DIRECTORY")
DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "..", "app", "data", "pabot.db"))

container_manager: ContainerManager | None = None


_STARTING_MSG = "Starting up your assistant, this can take a few seconds..."
_ERROR_MSG = "Something went wrong. Please try again in a minute."
_BUSY_MSG = "The bot is at capacity right now. Please try again in a few minutes."


async def _client_for(chat_id: int, send=None) -> OpencodeClient:
    if not container_manager:
        return OpencodeClient(OPENCODE_BASE_URL, OPENCODE_DIRECTORY)
    if send is not None and not container_manager.is_running(chat_id):
        await send(_STARTING_MSG)
    url = await asyncio.to_thread(container_manager.ensure_running, chat_id)
    client = OpencodeClient(url, OPENCODE_DIRECTORY)
    try:
        await client.wait_until_ready()
    except TimeoutError:
        await client.close()
        await asyncio.to_thread(container_manager.stop_container, chat_id)
        raise
    return client


async def _report_error(update: object, context):
    logger.error("update failed", exc_info=context.error)
    if isinstance(update, Update) and update.message:
        busy = isinstance(context.error, SandboxCapacityError)
        await update.message.reply_text(_BUSY_MSG if busy else _ERROR_MSG)


async def _send(update: Update, text: str):
    await update.message.reply_text(text)


async def start(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_start(client, chat_id, lambda t: _send(update, t))


async def help(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_help(client, chat_id, lambda t: _send(update, t), update.message.text)


async def new_session(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_new(client, chat_id, lambda t: _send(update, t), update.message.text)


async def list_sessions(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_sessions(client, chat_id, lambda t: _send(update, t), update.message.text)


async def switch_session(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_switch(client, chat_id, lambda t: _send(update, t), update.message.text)


async def active_session(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_active(client, chat_id, lambda t: _send(update, t), update.message.text)


async def stats(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_stats(client, chat_id, lambda t: _send(update, t), update.message.text)


async def commands(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_commands(client, chat_id, lambda t: _send(update, t), update.message.text)


async def provider(update: Update, _ctx):
    chat_id = update.effective_chat.id
    async with await _client_for(chat_id) as client:
        await cmd_provider(client, chat_id, lambda t: _send(update, t), update.message.text)


async def message(update: Update, _ctx):
    chat_id = update.effective_chat.id
    sender = lambda t: _send(update, t)
    with get_tracer().start_as_current_span("message") as span:
        span.set_attribute("chat_id", chat_id)
        span.set_attribute("text_length", len(update.message.text or ""))
        async with await _client_for(chat_id, sender) as client:
            await handle_message(client, chat_id, sender, update.message.text)


def _cleanup_loop(interval: float = 60.0):
    while True:
        time.sleep(interval)
        try:
            if container_manager:
                container_manager.cleanup_idle()
        except Exception:
            logger.exception("cleanup cycle failed")


def main():
    if not TELEGRAM_BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN is not set")

    global container_manager

    setup_telemetry()
    init_db(DB_PATH)
    try:
        container_manager = ContainerManager(DB_PATH)
        logger.info("container manager initialized")
        import threading
        t = threading.Thread(target=_cleanup_loop, daemon=True)
        t.start()
    except Exception as e:
        logger.warning("container manager unavailable, falling back to shared opencode: %s", e)

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_error_handler(_report_error)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help))
    app.add_handler(CommandHandler("new", new_session))
    app.add_handler(CommandHandler("sessions", list_sessions))
    app.add_handler(CommandHandler("switch", switch_session))
    app.add_handler(CommandHandler("active", active_session))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("commands", commands))
    app.add_handler(CommandHandler("provider", provider))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))
    print("Bot started. Press Ctrl+C to stop.")
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        app.run_polling()
    finally:
        loop.close()


if __name__ == "__main__":
    main()
