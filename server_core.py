
import os
import time
import uuid
import hashlib
import logging

import aiosqlite

from config import config


logger = logging.getLogger("nevpn.server_core")


class NeVPNServerCore:

    VERSION = "1.0 ULTRA"

    def __init__(self):
        self.database = config.DATABASE

    @staticmethod
    def generate_client_id(user_id: int) -> str:
        value = f"{user_id}:{uuid.uuid4().hex}"
        return hashlib.sha256(
            value.encode()
        ).hexdigest()

    async def initialize(self):
        os.makedirs("database", exist_ok=True)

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

            await db.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_vpn_clients_user
                ON vpn_clients(user_id)
            """)

            await db.commit()

        logger.info("NEVPN SERVER CORE INITIALIZED")

    async def register_client(
        self,
        user_id: int,
        client_name: str
    ):
        if user_id <= 0:
            raise ValueError("Invalid user ID")

        client_name = client_name.strip()

        if not client_name or len(client_name) > 64:
            raise ValueError("Invalid client name")

        client_id = self.generate_client_id(user_id)
        now = int(time.time())

        async with aiosqlite.connect(self.database) as db:
            await db.execute("""
                INSERT INTO vpn_clients (
                    client_id,
                    user_id,
                    client_name,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, 'pending', ?, ?)
            """, (
                client_id,
                user_id,
                client_name,
                now,
                now
            ))

            await db.commit()

        return {
            "client_id": client_id,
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
                "client_name": row[1],
                "status": row[2],
                "created_at": row[3]
            }
            for row in rows
        ]

    async def get_client(self, client_id: str):
        async with aiosqlite.connect(self.database) as db:
            cursor = await db.execute("""
                SELECT
                    client_id,
                    user_id,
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
            "client_name": row[2],
            "status": row[3],
            "created_at": row[4]
        }

    async def revoke_client(
        self,
        client_id: str,
        user_id: int
    ):
        now = int(time.time())

        async with aiosqlite.connect(self.database) as db:
            cursor = await db.execute("""
                UPDATE vpn_clients
                SET status = 'revoked',
                    updated_at = ?
                WHERE client_id = ?
                  AND user_id = ?
                  AND status != 'revoked'
            """, (
                now,
                client_id,
                user_id
            ))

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
