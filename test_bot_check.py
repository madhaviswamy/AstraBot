import asyncio

import bot.check as check
import bot.main as main
from bot.opencode_client import MessagePart, PromptResponse, SessionInfo

PROMPT = "Reply with only the word OK"
MODEL_REPLY = "OK"
SANDBOX_URL = "http://pabot-opencode-check:4096"


class _FakeContainerManager:
    def __init__(self):
        self.started_for = []
        self.stopped_for = []

    def ensure_running(self, chat_id):
        self.started_for.append(chat_id)
        return SANDBOX_URL

    def stop_container(self, chat_id):
        self.stopped_for.append(chat_id)


def _fake_client_class(reply_parts=None, error=None):
    class FakeClient:
        def __init__(self, base_url, directory=None):
            self.base_url = base_url

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def wait_until_ready(self, **kwargs):
            pass

        async def create_session(self, title=None, parent_id=None):
            return SessionInfo(id="ses_1", title=title or "", created=0, updated=0)

        async def send_prompt(self, session_id, text, agent=None):
            if error:
                raise error
            return PromptResponse(message_id="msg_1", parts=reply_parts)

    return FakeClient


def test_check_returns_the_bot_reply_for_the_check_user(tmp_path, monkeypatch):
    manager = _FakeContainerManager()
    monkeypatch.setattr(main, "OpencodeClient", _fake_client_class([MessagePart(type="text", text=MODEL_REPLY)]))

    ok, reply = asyncio.run(check.run_check(PROMPT, manager, str(tmp_path / "pabot.db")))

    assert ok
    assert reply == MODEL_REPLY
    assert manager.started_for == [check.CHECK_CHAT_ID]


def test_check_removes_its_sandbox_afterwards(tmp_path, monkeypatch):
    manager = _FakeContainerManager()
    monkeypatch.setattr(main, "OpencodeClient", _fake_client_class([MessagePart(type="text", text=MODEL_REPLY)]))

    asyncio.run(check.run_check(PROMPT, manager, str(tmp_path / "pabot.db")))

    assert manager.stopped_for == [check.CHECK_CHAT_ID]


def test_check_fails_when_the_bot_cannot_answer(tmp_path, monkeypatch):
    manager = _FakeContainerManager()
    monkeypatch.setattr(main, "OpencodeClient", _fake_client_class(error=RuntimeError("sandbox down")))

    ok, _ = asyncio.run(check.run_check(PROMPT, manager, str(tmp_path / "pabot.db")))

    assert not ok
    assert manager.stopped_for == [check.CHECK_CHAT_ID]


def test_check_fails_when_the_model_returns_no_text(tmp_path, monkeypatch):
    manager = _FakeContainerManager()
    monkeypatch.setattr(main, "OpencodeClient", _fake_client_class([]))

    ok, _ = asyncio.run(check.run_check(PROMPT, manager, str(tmp_path / "pabot.db")))

    assert not ok
