import asyncio
from unittest.mock import Mock

import bot.main as main
from bot.opencode_client import OpencodeClient

CHAT_ID = 1
CONTAINER_URL = "http://pabot-opencode-1:4096"
PROVIDER = ("anthropic", "secret-key")


def _manager(*, running):
    manager = Mock()
    manager.db.get_user_provider.return_value = PROVIDER
    manager.is_running.return_value = running
    manager.ensure_running.return_value = CONTAINER_URL
    return manager


class _ReadyClient(OpencodeClient):
    async def wait_until_ready(self, **kwargs):
        pass


def _collect_messages(manager, monkeypatch):
    monkeypatch.setattr(main, "container_manager", manager)
    monkeypatch.setattr(main, "OpencodeClient", _ReadyClient)
    sent = []

    async def send(text):
        sent.append(text)

    async def run():
        client = await main._client_for(CHAT_ID, send)
        await client.close()

    asyncio.run(run())
    return sent


def test_tells_user_when_a_cold_start_is_needed(monkeypatch):
    manager = _manager(running=False)

    sent = _collect_messages(manager, monkeypatch)

    assert sent, "user should be notified before the blocking container start"
    manager.ensure_running.assert_called_once_with(CHAT_ID)


def test_stays_quiet_when_container_already_running(monkeypatch):
    manager = _manager(running=True)

    sent = _collect_messages(manager, monkeypatch)

    assert sent == []
