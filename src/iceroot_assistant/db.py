from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import aiosqlite


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS users (
                    telegram_id INTEGER PRIMARY KEY,
                    language TEXT NOT NULL DEFAULT 'en',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS watches (
                    telegram_id INTEGER NOT NULL,
                    validator_key TEXT NOT NULL,
                    validator_name TEXT NOT NULL,
                    validator_address TEXT NOT NULL,
                    last_state TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (telegram_id, validator_key),
                    FOREIGN KEY (telegram_id) REFERENCES users(telegram_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS seen_events (
                    telegram_id INTEGER NOT NULL,
                    event_key TEXT NOT NULL,
                    seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (telegram_id, event_key)
                );
                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            result = await (await db.execute("PRAGMA quick_check")).fetchone()
            if not result or result[0] != "ok":
                raise RuntimeError(
                    "SQLite integrity check failed; preserve the database for recovery"
                )
            await db.commit()

    async def ensure_user(self, telegram_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO users(telegram_id) VALUES (?)", (telegram_id,)
            )
            await db.commit()

    async def language(self, telegram_id: int) -> str:
        await self.ensure_user(telegram_id)
        async with aiosqlite.connect(self.path) as db:
            row = await (
                await db.execute(
                    "SELECT language FROM users WHERE telegram_id=?", (telegram_id,)
                )
            ).fetchone()
        return str(row[0]) if row else "en"

    async def set_language(self, telegram_id: int, language: str) -> None:
        await self.ensure_user(telegram_id)
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE users SET language=? WHERE telegram_id=?",
                (language, telegram_id),
            )
            await db.commit()

    async def add_watch(
        self, telegram_id: int, name: str, address: str, max_watches: int
    ) -> bool:
        await self.ensure_user(telegram_id)
        async with aiosqlite.connect(self.path) as db:
            count = (
                await (
                    await db.execute(
                        "SELECT COUNT(*) FROM watches WHERE telegram_id=?",
                        (telegram_id,),
                    )
                ).fetchone()
            )[0]
            existing = await (
                await db.execute(
                    "SELECT 1 FROM watches WHERE telegram_id=? AND validator_key=?",
                    (telegram_id, name.lower()),
                )
            ).fetchone()
            if existing:
                return True
            if count >= max_watches:
                return False
            await db.execute(
                "INSERT INTO watches(telegram_id,validator_key,validator_name,validator_address) VALUES(?,?,?,?)",
                (telegram_id, name.lower(), name, address),
            )
            await db.commit()
        return True

    async def remove_watch(self, telegram_id: int, identifier: str) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "DELETE FROM watches WHERE telegram_id=? AND (validator_key=? OR validator_address=?)",
                (telegram_id, identifier.lower(), identifier),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def watches(self, telegram_id: int | None = None) -> list[dict[str, Any]]:
        query = "SELECT telegram_id,validator_key,validator_name,validator_address,last_state FROM watches"
        params: tuple[Any, ...] = ()
        if telegram_id is not None:
            query += " WHERE telegram_id=?"
            params = (telegram_id,)
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            rows = await (await db.execute(query, params)).fetchall()
        return [dict(row) for row in rows]

    async def update_state(
        self, telegram_id: int, key: str, state: dict[str, Any]
    ) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE watches SET last_state=? WHERE telegram_id=? AND validator_key=?",
                (json.dumps(state, separators=(",", ":")), telegram_id, key),
            )
            await db.commit()

    async def mark_event(self, telegram_id: int, event_key: str) -> bool:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "DELETE FROM seen_events WHERE seen_at < datetime('now', '-30 days')"
            )
            cursor = await db.execute(
                "INSERT OR IGNORE INTO seen_events(telegram_id,event_key) VALUES(?,?)",
                (telegram_id, event_key),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def event_seen(self, telegram_id: int, event_key: str) -> bool:
        async with aiosqlite.connect(self.path) as db:
            row = await (
                await db.execute(
                    "SELECT 1 FROM seen_events WHERE telegram_id=? AND event_key=?",
                    (telegram_id, event_key),
                )
            ).fetchone()
        return row is not None

    async def delete_user(self, telegram_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("DELETE FROM watches WHERE telegram_id=?", (telegram_id,))
            await db.execute(
                "DELETE FROM seen_events WHERE telegram_id=?", (telegram_id,)
            )
            await db.execute("DELETE FROM users WHERE telegram_id=?", (telegram_id,))
            await db.execute(
                "DELETE FROM app_state WHERE key=?",
                (f"network-finality:{telegram_id}",),
            )
            await db.commit()

    async def app_state(self, key: str) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            row = await (
                await db.execute("SELECT value FROM app_state WHERE key=?", (key,))
            ).fetchone()
        if not row:
            return None
        try:
            value = json.loads(row[0])
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            return None

    async def set_app_state(self, key: str, value: dict[str, Any]) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO app_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, separators=(",", ":"))),
            )
            await db.commit()
