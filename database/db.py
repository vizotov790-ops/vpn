
import os
import time
import aiosqlite

from config import config


async def init_db():
    os.makedirs("database", exist_ok=True)

    async with aiosqlite.connect(config.DATABASE) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                is_blocked INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                admin_id INTEGER PRIMARY KEY,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS subscriptions (
                user_id INTEGER PRIMARY KEY,
                plan TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                granted_by INTEGER,
                updated_at INTEGER NOT NULL
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS subscription_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                plan TEXT,
                days INTEGER,
                admin_id INTEGER,
                created_at INTEGER NOT NULL
            )
        """)

        cursor = await db.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in await cursor.fetchall()]

        if "is_blocked" not in columns:
            await db.execute("""
                ALTER TABLE users
                ADD COLUMN is_blocked INTEGER DEFAULT 0
            """)

        for admin_id in config.ADMIN_IDS:
            await db.execute("""
                INSERT OR IGNORE INTO admins (admin_id)
                VALUES (?)
            """, (admin_id,))

        await db.commit()


async def register_user(user):
    async with aiosqlite.connect(config.DATABASE) as db:
        await db.execute("""
            INSERT INTO users (user_id, username, first_name)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name
        """, (
            user.id,
            user.username,
            user.first_name
        ))

        await db.commit()


async def is_admin(user_id):
    async with aiosqlite.connect(config.DATABASE) as db:
        cursor = await db.execute("""
            SELECT 1 FROM admins
            WHERE admin_id = ?
        """, (user_id,))

        return await cursor.fetchone() is not None


async def get_user_count():
    async with aiosqlite.connect(config.DATABASE) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM users"
        )
        return (await cursor.fetchone())[0]


async def get_subscription(user_id):
    now = int(time.time())

    async with aiosqlite.connect(config.DATABASE) as db:
        cursor = await db.execute("""
            SELECT plan, expires_at, status
            FROM subscriptions
            WHERE user_id = ?
        """, (user_id,))

        row = await cursor.fetchone()

        if not row:
            return None

        plan, expires_at, status = row

        if status == "active" and expires_at <= now:
            await db.execute("""
                UPDATE subscriptions
                SET status = 'expired', updated_at = ?
                WHERE user_id = ?
            """, (now, user_id))

            await db.commit()
            status = "expired"

        return {
            "plan": plan,
            "expires_at": expires_at,
            "status": status
        }


async def grant_subscription(user_id, plan, days, admin_id):
    if days not in (7, 30, 90, 180, 365):
        raise ValueError("Unsupported subscription duration")

    now = int(time.time())

    async with aiosqlite.connect(config.DATABASE) as db:
        await db.execute("BEGIN IMMEDIATE")

        cursor = await db.execute("""
            SELECT expires_at, status
            FROM subscriptions
            WHERE user_id = ?
        """, (user_id,))

        current = await cursor.fetchone()

        if current and current[1] == "active" and current[0] > now:
            expires_at = current[0] + days * 86400
        else:
            expires_at = now + days * 86400

        await db.execute("""
            INSERT INTO subscriptions (
                user_id, plan, expires_at,
                status, granted_by, updated_at
            )
            VALUES (?, ?, ?, 'active', ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                plan = excluded.plan,
                expires_at = excluded.expires_at,
                status = 'active',
                granted_by = excluded.granted_by,
                updated_at = excluded.updated_at
        """, (
            user_id,
            plan,
            expires_at,
            admin_id,
            now
        ))

        await db.execute("""
            INSERT INTO subscription_history (
                user_id, action, plan,
                days, admin_id, created_at
            )
            VALUES (?, 'grant', ?, ?, ?, ?)
        """, (
            user_id,
            plan,
            days,
            admin_id,
            now
        ))

        await db.commit()

    return expires_at


async def revoke_subscription(user_id, admin_id):
    now = int(time.time())

    async with aiosqlite.connect(config.DATABASE) as db:
        cursor = await db.execute("""
            SELECT plan FROM subscriptions
            WHERE user_id = ? AND status = 'active'
        """, (user_id,))

        row = await cursor.fetchone()

        if not row:
            return False

        await db.execute("""
            UPDATE subscriptions
            SET status = 'revoked', updated_at = ?
            WHERE user_id = ?
        """, (now, user_id))

        await db.execute("""
            INSERT INTO subscription_history (
                user_id, action, plan,
                admin_id, created_at
            )
            VALUES (?, 'revoke', ?, ?, ?)
        """, (
            user_id,
            row[0],
            admin_id,
            now
        ))

        await db.commit()

        return True
