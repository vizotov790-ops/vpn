NeVPNbot CLOUD
Telegram subscription-management bot based on the saved NeVPNbot handlers and SQLite layer.
Included
Existing user and admin keyboards/callbacks from the saved handlers.py.
START (7 days), BASIC (30), PRO (90), ULTRA (180), MAX (365).
Manual grant/extend/revoke, user notifications and user statistics.
SQLite user/subscription/history tables.
Telegram long polling worker (python main.py).
Environment variables
BOT_TOKEN — Telegram bot token (required; keep it secret).
ADMIN_IDS — comma-separated Telegram numeric user IDs, e.g. 123456789,987654321.
DATABASE_PATH — optional SQLite file path; default database/nevpn.db.
SUPPORT_USERNAME — support username without @; default fuckanomalsky.
Deploy
Build command: pip install -r requirements.txt Start command: python main.py
Deploy as a background/worker process, not a static website. Ensure the host provides persistent storage if subscription data must survive redeploys/restarts; SQLite on an ephemeral filesystem can be lost.
Important behavior
The existing 🔐 Подключить VPN button remains. In this CLOUD edition it checks the subscription and explicitly reports that the VPN tunnel is not configured in this worker. This package does not start Xray, create tunnels, or host VPN traffic. It is not a way to bypass a hosting-provider account suspension; use it only on a host that authorizes the bot workload.
