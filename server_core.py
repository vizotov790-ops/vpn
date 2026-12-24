import hashlib
import logging
import sqlite3
import uuid

from datetime import datetime, timezone

from config import config


logger = logging.getLogger("nevpn.server_core")


class NeVPNServerCore:
    VERSION = "4.0 ASTRA REALITY"
    MAX_DEVICES = 5

    def __init__(self):
        self.database = config.DATABASE

    def _connect(self):
        connection = sqlite3.connect(
            self.database,
            timeout=30
        )
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _now():
        return int(
            datetime.now(timezone.utc).timestamp()
        )

    def initialize(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS vpn_clients (
                    client_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    client_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    vless_uuid TEXT
                )
            """)

            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(vpn_clients)"
                ).fetchall()
            }

            if "vless_uuid" not in columns:
                connection.execute("""
                    ALTER TABLE vpn_clients
                    ADD COLUMN vless_uuid TEXT
                """)

            rows = connection.execute("""
                SELECT client_id
                FROM vpn_clients
                WHERE vless_uuid IS NULL
                   OR vless_uuid = ''
            """).fetchall()

            for row in rows:
                connection.execute("""
                    UPDATE vpn_clients
                    SET vless_uuid = ?
                    WHERE client_id = ?
                """, (
                    str(uuid.uuid4()),
                    row["client_id"]
                ))

            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_vpn_clients_user
                ON vpn_clients(user_id)
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_vpn_clients_status
                ON vpn_clients(status)
            """)

            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                idx_vpn_clients_uuid
                ON vpn_clients(vless_uuid)
            """)

        logger.info("NeVPN Server Core initialized")

    def check_access(self, user_id):
        now = self._now()

        with self._connect() as connection:
            row = connection.execute("""
                SELECT status, expires_at
                FROM subscriptions
                WHERE user_id = ?
                ORDER BY expires_at DESC
                LIMIT 1
            """, (int(user_id),)).fetchone()

        if not row:
            return False

        try:
            return (
                row["status"] == "active"
                and float(row["expires_at"]) > now
            )
        except (TypeError, ValueError):
            return False

    @staticmethod
    def generate_vless_uuid():
        return str(uuid.uuid4())

    @staticmethod
    def generate_client_id(user_id):
        unique_value = (
            str(user_id)
            + ":"
            + str(uuid.uuid4())
        )

        return hashlib.sha256(
            unique_value.encode()
        ).hexdigest()[:32]

    def register_client(self, user_id, client_name):
        user_id = int(user_id)
        client_name = str(client_name).strip()

        if not client_name:
            raise ValueError("Название устройства пустое")

        if len(client_name) > 40:
            raise ValueError("Название устройства слишком длинное")

        if not self.check_access(user_id):
            raise PermissionError(
                "Активная подписка не найдена"
            )

        with self._connect() as connection:
            count = connection.execute("""
                SELECT COUNT(*) AS total
                FROM vpn_clients
                WHERE user_id = ?
                  AND status IN ('pending', 'active')
            """, (user_id,)).fetchone()["total"]

            if count >= self.MAX_DEVICES:
                raise ValueError(
                    "Достигнут лимит устройств"
                )

            client_id = self.generate_client_id(user_id)
            client_uuid = self.generate_vless_uuid()
            now = self._now()

            connection.execute("""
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
                client_uuid
            ))

        return {
            "client_id": client_id,
            "user_id": user_id,
            "client_name": client_name,
            "status": "pending",
            "vless_uuid": client_uuid
        }

    def get_clients(self, user_id):
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT *
                FROM vpn_clients
                WHERE user_id = ?
                ORDER BY created_at DESC
            """, (int(user_id),)).fetchall()

        return [dict(row) for row in rows]

    def get_client(self, client_id):
        with self._connect() as connection:
            row = connection.execute("""
                SELECT *
                FROM vpn_clients
                WHERE client_id = ?
            """, (str(client_id),)).fetchone()

        return dict(row) if row else None

    def get_active_vless_clients(self):
        now = self._now()

        with self._connect() as connection:
            rows = connection.execute("""
                SELECT
                    vc.client_id,
                    vc.user_id,
                    vc.client_name,
                    vc.vless_uuid,
                    vc.status
                FROM vpn_clients AS vc
                INNER JOIN subscriptions AS s
                    ON s.user_id = vc.user_id
                WHERE vc.status = 'active'
                  AND s.status = 'active'
                  AND CAST(s.expires_at AS REAL) > ?
                ORDER BY vc.created_at ASC
            """, (now,)).fetchall()

        return [dict(row) for row in rows]

    def activate_client(self, client_id, user_id):
        user_id = int(user_id)

        if not self.check_access(user_id):
            return False

        with self._connect() as connection:
            cursor = connection.execute("""
                UPDATE vpn_clients
                SET status = 'active',
                    updated_at = ?
                WHERE client_id = ?
                  AND user_id = ?
                  AND status IN ('pending', 'active')
            """, (
                self._now(),
                str(client_id),
                user_id
            ))

            return cursor.rowcount > 0

    def revoke_client(self, client_id, user_id):
        with self._connect() as connection:
            cursor = connection.execute("""
                UPDATE vpn_clients
                SET status = 'revoked',
                    updated_at = ?
                WHERE client_id = ?
                  AND user_id = ?
            """, (
                self._now(),
                str(client_id),
                int(user_id)
            ))

            return cursor.rowcount > 0


server_core = NeVPNServerCore()
