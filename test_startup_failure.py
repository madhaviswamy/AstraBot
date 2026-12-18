import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from telegram import Update

import bot.main as main
from bot.container_manager import SandboxCapacityError
from bot.opencode_client import OpencodeClient

CHAT_ID = 4242
SANDBOX_URL = "http://pabot-opencode-4242:4096"


class NeverReadyClient(OpencodeClient):
    async def wait_until_ready(self, **kwargs):
        raise TimeoutError("sandbox did not start")


def _manager():
    manager = Mock()
    manager.db.get_user_provider.return_value = ("anthropic", "secret-key")
    manager.is_running.return_value = True
    manager.ensure_running.return_value = SANDBOX_URL
    return manager


def test_sandbox_that_never_starts_is_removed_so_the_next_message_starts_a_fresh_one(monkeypatch):
    manager = _manager()
    monkeypatch.setattr(main, "container_manager", manager)
    monkeypatch.setattr(main, "OpencodeClient", NeverReadyClient)

    with pytest.raises(TimeoutError):
        asyncio.run(main._client_for(CHAT_ID))

    manager.stop_container.assert_called_once_with(CHAT_ID)


def test_user_is_told_when_their_message_could_not_be_handled():
    update = Mock(spec=Update)
    update.message.reply_text = AsyncMock()
    context = Mock(error=TimeoutError("sandbox did not start"))

    asyncio.run(main._report_error(update, context))

    update.message.reply_text.assert_awaited_once()


def test_errors_without_a_user_message_are_reported_without_replying():
    context = Mock(error=RuntimeError("polling failed"))

    asyncio.run(main._report_error(None, context))


def test_user_is_asked_to_retry_later_when_the_server_is_full():
    update = Mock(spec=Update)
    update.message.reply_text = AsyncMock()
    other_update = Mock(spec=Update)
    other_update.message.reply_text = AsyncMock()

    asyncio.run(main._report_error(update, Mock(error=SandboxCapacityError("full"))))
    asyncio.run(main._report_error(other_update, Mock(error=RuntimeError("boom"))))

    full_message = update.message.reply_text.await_args.args[0]
    generic_message = other_update.message.reply_text.await_args.args[0]
    assert full_message != generic_message
