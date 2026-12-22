import os
import time
import uuid
import hashlib
import logging

import aiosqlite

from config import config


logger = logging.getLogger("nevpn.server_core")


class NeVPNServerCore:
    """SQLite-backed VPN device registry with per-device VLESS UUIDs."""

    VERSION = "1.1 ULTRA"
    MAX_DEVICES = 5

    def __init__(self):
        self.database = config.DATABASE

    @staticmethod
    def generate_client_id(user_id: int) -> str:
        value = f"{user_id}:{uuid.uuid4().hex}"
        return hashlib.sha256(value.encode()).hexdigest()

    @staticmethod
    def generate_vless_uuid() -> str:
        return str(uuid.uuid4())

    async def initialize(self):
        os.makedirs(os.path.dirname(self.database) or ".", exist_ok=True)

        async with aiosqlite.connect(self.database) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS vpn_clients (
                    client_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    client_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
            """)

            # Safe migration for databases created by the previous version.
            cursor = await db.execute("PRAGMA table_info(vpn_clients)")
            columns = {row[1] for row in await cursor.fetchall()}

            if "vless_uuid" not in columns:
                await db.execute(
                    "ALTER TABLE vpn_clients ADD COLUMN vless_uuid TEXT"
                )

            # Existing records receive their own UUID without changing their IDs.
            cursor = await db.execute("""
                SELECT client_id
                FROM vpn_clients
                WHERE vless_uuid IS NULL OR vless_uuid = ''
            """)
            old_clients = await cursor.fetchall()

            for row in old_clients:
                await db.execute("""
                    UPDATE vpn_clients
                    SET vless_uuid = ?
                    WHERE client_id = ?
                """, (self.generate_vless_uuid(), row[0]))

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_vpn_clients_user
                ON vpn_clients(user_id)
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_vpn_clients_user_status
                ON vpn_clients(user_id, status)
            """)

            await db.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_vpn_clients_vless_uuid
                ON vpn_clients(vless_uuid)
                WHERE vless_uuid IS NOT NULL
            """)

            await db.commit()

        logger.info("NEVPN SERVER CORE INITIALIZED")

    async def register_client(self, user_id: int, client_name: str):
        if user_id <= 0:
            raise ValueError("Invalid user ID")

        client_name = client_name.strip()
        if not client_name or len(client_name) > 64:
            raise ValueError("Invalid client name")

        access = await self.check_access(user_id)
        if not access["allowed"]:
            raise PermissionError(access["reason"])

        now = int(time.time())
        client_id = self.generate_client_id(user_id)
        vless_uuid = self.generate_vless_uuid()

        async with aiosqlite.connect(self.database) as db:
            # Serialize device-count check + insert to prevent exceeding the cap.
            await db.execute("BEGIN IMMEDIATE")

            cursor = await db.execute("""
                SELECT COUNT(*)
                FROM vpn_clients
                WHERE user_id = ?
                  AND status IN ('pending', 'active')
            """, (user_id,))
            active_count = (await cursor.fetchone())[0]

            if active_count >= self.MAX_DEVICES:
                await db.rollback()
                raise ValueError(
                    f"Maximum {self.MAX_DEVICES} devices per user"
                )

            await db.execute("""
                INSERT INTO vpn_clients (
                    client_id,
                    user_id,
                    client_name,
                    status,
                    created_at,
                    updated_at,
                    vless_uuid
                )
                VALUES (?, ?, ?, 'pending', ?, ?, ?)
            """, (
                client_id,
                user_id,
                client_name,
                now,
                now,
                vless_uuid
            ))

            await db.commit()

        return {
            "client_id": client_id,
            "vless_uuid": vless_uuid,
            "user_id": user_id,
            "client_name": client_name,
            "status": "pending",
            "created_at": now
        }

    async def get_clients(self, user_id: int):
        async with aiosqlite.connect(self.database) as db:
            cursor = await db.execute("""
                SELECT
                    client_id,
                    vless_uuid,
                    client_name,
                    status,
                    created_at
                FROM vpn_clients
                WHERE user_id = ?
                ORDER BY created_at DESC
            """, (user_id,))
            rows = await cursor.fetchall()

        return [
            {
                "client_id": row[0],
                "vless_uuid": row[1],
                "client_name": row[2],
                "status": row[3],
                "created_at": row[4]
            }
            for row in rows
        ]

    async def get_client(self, client_id: str):
        async with aiosqlite.connect(self.database) as db:
            cursor = await db.execute("""
                SELECT
                    client_id,
                    user_id,
                    vless_uuid,
                    client_name,
                    status,
                    created_at
                FROM vpn_clients
                WHERE client_id = ?
            """, (client_id,))
            row = await cursor.fetchone()

        if not row:
            return None

        return {
            "client_id": row[0],
            "user_id": row[1],
            "vless_uuid": row[2],
            "client_name": row[3],
            "status": row[4],
            "created_at": row[5]
        }

    async def get_active_vless_clients(self):
        """Return non-revoked clients for the Xray configuration builder."""
        async with aiosqlite.connect(self.database) as db:
            cursor = await db.execute("""
                SELECT
                    client_id,
                    user_id,
                    vless_uuid,
                    client_name,
                    status
                FROM vpn_clients
                WHERE status IN ('pending', 'active')
                  AND vless_uuid IS NOT NULL
                  AND vless_uuid != ''
                ORDER BY created_at ASC
            """)
            rows = await cursor.fetchall()

        return [
            {
                "client_id": row[0],
                "user_id": row[1],
                "vless_uuid": row[2],
                "client_name": row[3],
                "status": row[4]
            }
            for row in rows
        ]

    async def activate_client(self, client_id: str, user_id: int):
        now = int(time.time())
        async with aiosqlite.connect(self.database) as db:
            cursor = await db.execute("""
                UPDATE vpn_clients
                SET status = 'active',
                    updated_at = ?
                WHERE client_id = ?
                  AND user_id = ?
                  AND status = 'pending'
            """, (now, client_id, user_id))
            await db.commit()
            return cursor.rowcount > 0

    async def revoke_client(self, client_id: str, user_id: int):
        now = int(time.time())
        async with aiosqlite.connect(self.database) as db:
            cursor = await db.execute("""
                UPDATE vpn_clients
                SET status = 'revoked',
                    updated_at = ?
                WHERE client_id = ?
                  AND user_id = ?
                  AND status != 'revoked'
            """, (now, client_id, user_id))
            await db.commit()
            return cursor.rowcount > 0

    async def check_access(self, user_id: int):
        from database.db import get_subscription

        subscription = await get_subscription(user_id)

        if not subscription:
            return {
                "allowed": False,
                "reason": "subscription_not_found"
            }

        if subscription["status"] != "active":
            return {
                "allowed": False,
                "reason": "subscription_inactive"
            }

        if subscription["expires_at"] <= int(time.time()):
            return {
                "allowed": False,
                "reason": "subscription_expired"
            }

        return {
            "allowed": True,
            "plan": subscription["plan"],
            "expires_at": subscription["expires_at"]
        }


server_core = NeVPNServerCore()
