from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx

from bot.telemetry import get_tracer

logger = logging.getLogger(__name__)


@dataclass
class SessionInfo:
    id: str
    title: str
    created: int
    updated: int


@dataclass
class MessagePart:
    type: str
    text: str | None = None
    tool: str | None = None
    call_id: str | None = None
    state: dict[str, Any] | None = None


@dataclass
class PromptResponse:
    message_id: str
    parts: list[MessagePart]


class OpencodeClient:
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:4096",
        directory: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.directory = directory
        self._client = httpx.AsyncClient(timeout=300.0, transport=transport)

    def _params(self) -> dict[str, str]:
        if self.directory:
            return {"directory": self.directory}
        return {}

    async def wait_until_ready(self, timeout_seconds: float = 60, poll_seconds: float = 1) -> None:
        """Waits until the OpenCode server answers, for sandboxes that are still starting."""
        deadline = time.monotonic() + timeout_seconds
        while True:
            try:
                resp = await self._client.get(f"{self.base_url}/session", params=self._params(), timeout=5)
                if resp.status_code == 200:
                    return
            except httpx.TransportError:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError(f"OpenCode at {self.base_url} did not start within {timeout_seconds}s")
            await asyncio.sleep(poll_seconds)

    async def list_sessions(self) -> list[SessionInfo]:
        resp = await self._client.get(f"{self.base_url}/session", params=self._params())
        resp.raise_for_status()
        data = resp.json()
        return [
            SessionInfo(
                id=s["id"],
                title=s.get("title", ""),
                created=s["time"]["created"],
                updated=s["time"]["updated"],
            )
            for s in data
        ]

    async def create_session(self, title: str | None = None, parent_id: str | None = None) -> SessionInfo:
        body: dict[str, Any] = {}
        if title:
            body["title"] = title
        if parent_id:
            body["parentID"] = parent_id
        with get_tracer().start_as_current_span("create_session") as span:
            span.set_attribute("title", title or "")
            resp = await self._client.post(
                f"{self.base_url}/session",
                params=self._params(),
                json=body,
            )
            resp.raise_for_status()
            s = resp.json()
            span.set_attribute("session_id", s["id"])
            return SessionInfo(
                id=s["id"],
                title=s.get("title", ""),
                created=s["time"]["created"],
                updated=s["time"]["updated"],
            )

    async def send_prompt(self, session_id: str, text: str, agent: str | None = None) -> PromptResponse:
        body: dict[str, Any] = {
            "parts": [{"type": "text", "text": text}],
        }
        if agent:
            body["agent"] = agent

        with get_tracer().start_as_current_span("send_prompt") as span:
            span.set_attribute("session_id", session_id)
            span.set_attribute("text", text[:200])
            span.set_attribute("text_length", len(text))
            try:
                resp = await self._client.post(
                    f"{self.base_url}/session/{session_id}/message",
                    params=self._params(),
                    json=body,
                )
                resp.raise_for_status()
                data = resp.json()
                span.set_attribute("response_parts", len(data.get("parts", [])))
            except Exception as e:
                logger.exception("send_prompt failed session=%s", session_id)
                span.record_exception(e)
                raise

        parts = []
        for p in data.get("parts", []):
            part = MessagePart(type=p.get("type", "unknown"))
            if p["type"] == "text":
                part.text = p.get("text", "")
            elif p["type"] == "reasoning":
                part.text = p.get("text", "")
            elif p["type"] == "tool":
                part.tool = p.get("tool", "")
                part.call_id = p.get("callID", "")
                part.state = p.get("state", {})
            parts.append(part)

        return PromptResponse(
            message_id=data["info"]["id"],
            parts=parts,
        )

    async def get_session_messages(self, session_id: str) -> list[dict[str, Any]]:
        resp = await self._client.get(
            f"{self.base_url}/session/{session_id}/message",
            params=self._params(),
        )
        resp.raise_for_status()
        return resp.json()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self._client.aclose()

    async def close(self):
        await self._client.aclose()
