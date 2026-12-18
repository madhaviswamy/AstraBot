import asyncio

import bot.main as main
import bot.telegram_handler as handler
from bot.db import DB
from bot.opencode_client import MessagePart, OpencodeClient, PromptResponse, SessionInfo

CHAT_ID = 4242
PROMPT = "What is the capital of France?"
MODEL_REPLY = "Paris."
SANDBOX_URL = "http://pabot-opencode-4242:4096"


class _FakeClient:
    def __init__(self):
        self.prompts = []

    async def create_session(self, title=None, parent_id=None):
        return SessionInfo(id="ses_1", title=title or "", created=0, updated=0)

    async def send_prompt(self, session_id, text, agent=None):
        self.prompts.append(text)
        return PromptResponse(message_id="msg_1", parts=[MessagePart(type="text", text=MODEL_REPLY)])


class _FakeContainerManager:
    def __init__(self, db):
        self.db = db
        self.started_for = []

    def ensure_running(self, chat_id):
        self.started_for.append(chat_id)
        return SANDBOX_URL


def test_user_without_a_key_gets_an_answer(tmp_path):
    handler.init_db(str(tmp_path / "pabot.db"))
    client = _FakeClient()
    sent = []

    async def send(text):
        sent.append(text)

    asyncio.run(handler.handle_message(client, CHAT_ID, send, PROMPT))

    assert client.prompts == [PROMPT]
    assert sent[-1] == MODEL_REPLY


def test_user_without_a_key_is_routed_to_their_own_sandbox(tmp_path, monkeypatch):
    class ReadyClient(OpencodeClient):
        async def wait_until_ready(self, **kwargs):
            pass

    manager = _FakeContainerManager(DB(str(tmp_path / "pabot.db")))
    monkeypatch.setattr(main, "container_manager", manager)
    monkeypatch.setattr(main, "OpencodeClient", ReadyClient)

    client = asyncio.run(main._client_for(CHAT_ID))

    assert manager.started_for == [CHAT_ID]
    assert client.base_url == SANDBOX_URL
