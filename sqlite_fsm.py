import json
import aiosqlite
from typing import Any, Dict, Optional, Tuple
from aiogram.fsm.storage.base import BaseStorage, StorageKey, StateType

class SQLiteStorage(BaseStorage):
    def __init__(self, db_path: str = "fsm_states.db"):
        self.db_path = db_path

    async def _init_db(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS fsm_data (
                    user_id INTEGER,
                    chat_id INTEGER,
                    bot_id INTEGER,
                    destiny TEXT,
                    state TEXT,
                    data TEXT,
                    PRIMARY KEY (user_id, chat_id, bot_id, destiny)
                )
            """)
            await db.commit()

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        await self._init_db()
        state_str = state.state if hasattr(state, "state") else state
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO fsm_data (user_id, chat_id, bot_id, destiny, state)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, chat_id, bot_id, destiny) DO UPDATE SET state = excluded.state
            """, (key.user_id, key.chat_id, key.bot_id, key.destiny, state_str))
            await db.commit()

    async def get_state(self, key: StorageKey) -> Optional[str]:
        await self._init_db()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT state FROM fsm_data WHERE user_id=? AND chat_id=? AND bot_id=? AND destiny=?",
                (key.user_id, key.chat_id, key.bot_id, key.destiny)
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else None

    async def set_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        await self._init_db()
        data_json = json.dumps(data)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO fsm_data (user_id, chat_id, bot_id, destiny, data)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, chat_id, bot_id, destiny) DO UPDATE SET data = excluded.data
            """, (key.user_id, key.chat_id, key.bot_id, key.destiny, data_json))
            await db.commit()

    async def get_data(self, key: StorageKey) -> Dict[str, Any]:
        await self._init_db()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT data FROM fsm_data WHERE user_id=? AND chat_id=? AND bot_id=? AND destiny=?",
                (key.user_id, key.chat_id, key.bot_id, key.destiny)
            ) as cursor:
                row = await cursor.fetchone()
                return json.loads(row[0]) if row and row[0] else {}

    async def close(self) -> None:
        pass
