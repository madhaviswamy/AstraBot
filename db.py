from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

logger = logging.getLogger(__name__)

_PROVIDER_ENV_MAP = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "zen": "OPENCODE_API_KEY",
}


class DB:
    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    def _init_schema(self):
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                active_session_id TEXT,
                provider TEXT,
                api_key TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS containers (
                chat_id INTEGER PRIMARY KEY,
                container_name TEXT NOT NULL,
                last_active_at REAL NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        self._conn.commit()
        self._migrate()

    def _migrate(self):
        for col in ("provider", "api_key"):
            try:
                self._conn.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
            except sqlite3.OperationalError:
                pass
        self._conn.commit()

    def get_active_session(self, chat_id: int) -> str | None:
        row = self._conn.execute(
            "SELECT active_session_id FROM users WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        return row["active_session_id"] if row else None

    def set_active_session(self, chat_id: int, session_id: str):
        self._conn.execute(
            """
            INSERT INTO users (chat_id, active_session_id, created_at, updated_at)
            VALUES (?, ?, datetime('now'), datetime('now'))
            ON CONFLICT(chat_id) DO UPDATE SET
                active_session_id = excluded.active_session_id,
                updated_at = datetime('now')
            """,
            (chat_id, session_id),
        )
        self._conn.commit()

    def user_count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def register_container(self, chat_id: int, container_name: str):
        self._conn.execute(
            """
            INSERT INTO containers (chat_id, container_name, last_active_at)
            VALUES (?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                container_name = excluded.container_name,
                last_active_at = excluded.last_active_at
            """,
            (chat_id, container_name, time.time()),
        )
        self._conn.commit()

    def touch_container(self, chat_id: int):
        self._conn.execute(
            "UPDATE containers SET last_active_at = ? WHERE chat_id = ?",
            (time.time(), chat_id),
        )
        self._conn.commit()

    def remove_container(self, chat_id: int):
        self._conn.execute(
            "DELETE FROM containers WHERE chat_id = ?", (chat_id,)
        )
        self._conn.commit()

    def idle_containers(self, timeout_minutes: int) -> list[int]:
        cutoff = time.time() - timeout_minutes * 60
        rows = self._conn.execute(
            "SELECT chat_id FROM containers WHERE last_active_at < ?",
            (cutoff,),
        ).fetchall()
        return [r["chat_id"] for r in rows]

    SUPPORTED_PROVIDERS = list(_PROVIDER_ENV_MAP.keys())

    @staticmethod
    def provider_env_var(provider: str) -> str | None:
        return _PROVIDER_ENV_MAP.get(provider)

    def set_user_provider(self, chat_id: int, provider: str, api_key: str):
        self._conn.execute(
            """
            INSERT INTO users (chat_id, provider, api_key, created_at, updated_at)
            VALUES (?, ?, ?, datetime('now'), datetime('now'))
            ON CONFLICT(chat_id) DO UPDATE SET
                provider = excluded.provider,
                api_key = excluded.api_key,
                updated_at = datetime('now')
            """,
            (chat_id, provider, api_key),
        )
        self._conn.commit()

    def get_user_provider(self, chat_id: int) -> tuple[str, str] | None:
        row = self._conn.execute(
            "SELECT provider, api_key FROM users WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        if row and row["provider"] and row["api_key"]:
            return (row["provider"], row["api_key"])
        return None

    def close(self):
        self._conn.close()
