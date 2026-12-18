from __future__ import annotations

import logging

from bot.db import DB
from bot.opencode_client import OpencodeClient
from bot.telemetry import get_tracer

logger = logging.getLogger(__name__)

_db: DB | None = None


def init_db(db_path: str):
    global _db
    _db = DB(db_path)


def _get_session_id(chat_id: int) -> str | None:
    return _db.get_active_session(chat_id) if _db else None


def _set_session_id(chat_id: int, session_id: str):
    if _db:
        _db.set_active_session(chat_id, session_id)


WELCOME = (
    "Hi! I'm AstraBot, your personal AI assistant.\n\n"
    "I can help with coding, emails, research, planning, and more.\n\n"
    "Commands:\n"
    "/provider - configure your AI provider\n"
    "/new <title> - start a new conversation\n"
    "/sessions - list your conversations\n"
    "/switch <id> - switch between conversations\n"
    "/active - show current conversation\n"
    "/stats - show bot usage stats\n"
    "/commands - show all commands\n\n"
    "Just send me a message to get started!"
)

_ZEN_SIGNUP = "https://opencode.ai/docs/zen"

ERROR_REPLY = "Something went wrong. Try again."
NO_TEXT_REPLY = "No text response."
THINKING_REPLY = "Thinking..."

_NO_PROVIDER_MSG = (
    "You're on the free tier: OpenCode Zen's free models, no API key needed.\n\n"
    f"For more models, get a Zen key at {_ZEN_SIGNUP} and use:\n"
    "  /provider zen <your-zen-api-key>\n\n"
    "Or bring your own API key:\n"
    "  /provider anthropic <your-anthropic-key>\n"
    "  /provider openai <your-openai-key>\n"
    "  /provider groq <your-groq-key>\n"
    "  /provider gemini <your-gemini-key>\n\n"
    "Your key is stored securely and only used for your sessions."
)


async def cmd_start(client: OpencodeClient, chat_id: int, send):
    if _db and not _db.get_user_provider(chat_id):
        await send(WELCOME + "\n\n" + _NO_PROVIDER_MSG)
    else:
        await send(WELCOME)


async def cmd_help(client: OpencodeClient, chat_id: int, send, text: str):
    await send(WELCOME)


async def cmd_provider(client: OpencodeClient, chat_id: int, send, text: str):
    parts = text.split(maxsplit=2)
    if len(parts) == 1:
        existing = _db.get_user_provider(chat_id) if _db else None
        if existing:
            prov, _ = existing
            await send(
                f"Your provider: **{prov}**\n\n"
                "To change:\n"
                "  /provider <name> <api-key>\n\n"
                f"Available: {', '.join(DB.SUPPORTED_PROVIDERS)}\n\n"
                f"Free: zen (sign up at {_ZEN_SIGNUP})"
            )
        else:
            await send(_NO_PROVIDER_MSG)
        return

    provider = parts[1].lower()
    if provider not in DB.SUPPORTED_PROVIDERS:
        await send(f"Unsupported provider. Choose: {', '.join(DB.SUPPORTED_PROVIDERS)}")
        return

    if len(parts) < 3:
        if provider == "zen":
            await send(
                f"Usage: /provider zen <your-zen-api-key>\n\n"
                f"Sign up for a free Zen API key at {_ZEN_SIGNUP}"
            )
        else:
            await send(f"Usage: /provider {provider} <your-api-key>")
        return

    api_key = parts[2].strip()
    if not api_key:
        await send("API key cannot be empty.")
        return

    if _db:
        _db.set_user_provider(chat_id, provider, api_key)
    extra = ""
    if provider == "zen":
        extra = f" It uses Big Pickle (free) by default. See {_ZEN_SIGNUP} for more models."
    await send(
        f"✅ Provider set to **{provider}**.{extra}\n"
        "You can now send me a message to get started!"
    )


async def cmd_new(client: OpencodeClient, chat_id: int, send, text: str):
    title = text[5:].strip() if len(text) > 5 else None
    session = await client.create_session(title=title)
    _set_session_id(chat_id, session.id)
    await send(f"Created session `{session.id[:8]}...` ({title or 'untitled'}) and switched to it.")


async def cmd_sessions(client: OpencodeClient, chat_id: int, send, text: str):
    sessions = await client.list_sessions()
    if not sessions:
        await send("No sessions found. Create one with /new")
        return
    current = _get_session_id(chat_id)
    lines = []
    for s in sessions[:20]:
        marker = " -> active" if s.id == current else ""
        lines.append(f"`{s.id[:8]}...` {s.title}{marker}")
    await send("Sessions:\n" + "\n".join(lines))


async def cmd_switch(client: OpencodeClient, chat_id: int, send, text: str):
    parts = text.split(maxsplit=1)
    if len(parts) < 2:
        await send("Usage: /switch <session_id>")
        return
    session_id = parts[1]
    _set_session_id(chat_id, session_id)
    await send(f"Switched to session `{session_id[:8]}...`")


async def cmd_active(client: OpencodeClient, chat_id: int, send, text: str):
    session_id = _get_session_id(chat_id)
    if session_id:
        await send(f"Active session: `{session_id[:8]}...`")
    else:
        await send("No active session. Create one with /new")


async def cmd_stats(client: OpencodeClient, chat_id: int, send, text: str):
    sessions = await client.list_sessions()
    known = _db.user_count() if _db else 0
    await send(
        f"Users: {known}\n"
        f"OpenCode sessions: {len(sessions)}"
    )


async def cmd_commands(client: OpencodeClient, chat_id: int, send, text: str):
    await send(
        "Commands:\n"
        "/start - show welcome message\n"
        "/provider - configure your AI provider\n"
        "/new <title> - start a new conversation\n"
        "/sessions - list your conversations\n"
        "/switch <id> - switch between conversations\n"
        "/active - show current conversation\n"
        "/stats - show bot usage stats\n"
        "/commands - show all commands"
    )


async def handle_message(client: OpencodeClient, chat_id: int, send, text: str, agents: list[str] | None = None):
    with get_tracer().start_as_current_span("handle_message") as span:
        span.set_attribute("chat_id", chat_id)
        span.set_attribute("text", text[:200])

        session_id = _get_session_id(chat_id)
        if not session_id:
            logger.info("creating new session for chat_id=%s", chat_id)
            session = await client.create_session(title=f"Chat {chat_id}")
            _set_session_id(chat_id, session.id)
            session_id = session.id
            span.set_attribute("new_session", True)

        span.set_attribute("session_id", session_id)

        logger.info("sending prompt session=%s", session_id)
        await send(THINKING_REPLY)
        try:
            resp = await client.send_prompt(session_id, text)
            logger.info("got response with %d parts", len(resp.parts))
            output_parts = []
            for p in resp.parts:
                if p.type == "text" and p.text:
                    output_parts.append(p.text)
                elif p.type == "tool":
                    if p.state and p.state.get("status") == "completed":
                        output_parts.append(f"[tool: {p.tool} completed]")
            reply = "\n".join(output_parts) if output_parts else NO_TEXT_REPLY
            if len(reply) > 4000:
                reply = reply[:4000] + "\n\n... (truncated)"
                span.set_attribute("truncated", True)
            span.set_attribute("reply_length", len(reply))
            logger.info("sending reply len=%d", len(reply))
            await send(reply)
            logger.info("reply sent")
        except Exception as e:
            logger.exception("handle_message failed")
            span.record_exception(e)
            try:
                await send(ERROR_REPLY)
            except Exception:
                logger.exception("failed to send error message")
