"""Sends one prompt to a running OpenCode sandbox the way the bot does, with no model or API key chosen."""

from __future__ import annotations

import asyncio
import sys
import time

import httpx

from bot.opencode_client import OpencodeClient

BASE_URL = "http://127.0.0.1:4096"
DIRECTORY = "/project"


def wait_until_ready(timeout_seconds: int = 60) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{BASE_URL}/session", timeout=5).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    sys.exit("OpenCode server did not start")


async def main() -> None:
    async with OpencodeClient(base_url=BASE_URL, directory=DIRECTORY) as client:
        session = await client.create_session(title="smoke test")
        response = await client.send_prompt(session.id, "Reply with only the word OK")
        reply = "".join(p.text or "" for p in response.parts if p.type == "text").strip()
        print(f"reply: {reply!r}")
        if not reply:
            print(await client.get_session_messages(session.id))
            sys.exit("No text reply from the free tier")

if __name__ == "__main__":
    wait_until_ready()
    asyncio.run(main())
