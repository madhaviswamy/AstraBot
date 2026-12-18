import asyncio

import httpx
import pytest

import bot.main as main
from bot.db import DB
from bot.opencode_client import OpencodeClient

CHAT_ID = 4242
SANDBOX_URL = "http://pabot-opencode-4242:4096"


def _server_ready_after(failures):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if len(calls) <= failures:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json=[])

    return handler, calls


def test_wait_until_ready_returns_once_the_sandbox_answers():
    handler, calls = _server_ready_after(failures=2)
    client = OpencodeClient(SANDBOX_URL, transport=httpx.MockTransport(handler))

    asyncio.run(client.wait_until_ready(timeout_seconds=5, poll_seconds=0))

    assert len(calls) == 3


def test_wait_until_ready_gives_up_when_the_sandbox_never_answers():
    handler, _ = _server_ready_after(failures=10**6)
    client = OpencodeClient(SANDBOX_URL, transport=httpx.MockTransport(handler))

    with pytest.raises(TimeoutError):
        asyncio.run(client.wait_until_ready(timeout_seconds=0.05, poll_seconds=0))


class _FakeContainerManager:
    def __init__(self, db):
        self.db = db

    def ensure_running(self, chat_id):
        return SANDBOX_URL


def test_client_waits_for_the_users_sandbox_before_use(tmp_path, monkeypatch):
    waited_on = []

    class RecordingClient(OpencodeClient):
        async def wait_until_ready(self, **kwargs):
            waited_on.append(self.base_url)

    monkeypatch.setattr(main, "OpencodeClient", RecordingClient)
    monkeypatch.setattr(main, "container_manager", _FakeContainerManager(DB(str(tmp_path / "pabot.db"))))

    asyncio.run(main._client_for(CHAT_ID))

    assert waited_on == [SANDBOX_URL]
