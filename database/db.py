import aiosqlite
import os

from config import config


async def init_db():
    os.makedirs("database", exist_ok=True)

    async with aiosqlite.connect(config.DATABASE) as db:

        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS vpn_configs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                config_name TEXT,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        await db.commit()


async def register_user(user):
    async with aiosqlite.connect(config.DATABASE) as db:

        await db.execute("""
            INSERT OR IGNORE INTO users
            (user_id, username, first_name)
            VALUES (?, ?, ?)
        """, (
            user.id,
            user.username,
            user.first_name
        ))

        await db.commit()


async def get_user_count():
    async with aiosqlite.connect(config.DATABASE) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM users"
        )
        result = await cursor.fetchone()
        return result[0]
