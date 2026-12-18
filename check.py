"""Sends one prompt through the bot's message handler for a test user, without Telegram.

Run inside the bot container: python -m bot.check "<prompt>"
"""

from __future__ import annotations

import asyncio
import os
import sys

import bot.main as main
from bot.container_manager import ContainerManager
from bot.telegram_handler import ERROR_REPLY, NO_TEXT_REPLY, THINKING_REPLY, handle_message, init_db

CHECK_CHAT_ID = -1


async def run_check(prompt: str, manager, db_path: str) -> tuple[bool, str]:
    init_db(db_path)
    main.container_manager = manager
    replies: list[str] = []

    async def send(text: str):
        replies.append(text)

    try:
        async with await main._client_for(CHECK_CHAT_ID) as client:
            await handle_message(client, CHECK_CHAT_ID, send, prompt)
    finally:
        manager.stop_container(CHECK_CHAT_ID)

    answers = [r for r in replies if r != THINKING_REPLY]
    reply = answers[-1] if answers else ""
    ok = bool(reply) and reply not in (ERROR_REPLY, NO_TEXT_REPLY)
    return ok, reply


def main_cli() -> None:
    if len(sys.argv) < 2:
        sys.exit('Usage: python -m bot.check "<prompt>"')
    db_path = os.getenv("DB_PATH", main.DB_PATH)
    ok, reply = asyncio.run(run_check(sys.argv[1], ContainerManager(db_path), db_path))
    print(reply)
    if not ok:
        sys.exit("Check failed: the bot did not answer")


if __name__ == "__main__":
    main_cli()
