# Nexora Live Bot Management API

The live management service is separate from the offline Test Lab Preview bridge.

## Start

From the Engine repository root:

```bash
python scripts/run_management_bridge.py
```

By default it uses `data/botbuilder.sqlite3`, binds only to `127.0.0.1:8766`, initializes pending SQLite migrations, and prints a temporary administrator Bearer token. The token is valid only while this process runs.

To keep the same administrator token between restarts, set `NEXORA_MANAGEMENT_TOKEN` before starting the process. Use a random secret of at least 32 ASCII characters and keep it private.

On Android with Termux, run the same command from the Engine project directory. The Android app can then connect to `http://127.0.0.1:8766`. The app and service must share the same device and database file for loopback mode.

## Security boundary

- The service binds to loopback by default.
- Public IP addresses and all-interface binds are rejected.
- LAN binding requires an explicit `--allow-lan` flag and a specific private IPv4 address.
- Do not forward this port to the public Internet.
- The Bearer token is an administrator credential for the local management service. Anyone who obtains it can manage every bot in this database.
- The API never returns Rubika bot credentials and does not send messages or publish bots.
- Test Lab Preview remains a separate service and token.

## API

Every request requires `Authorization: Bearer <token>`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/v1/health` | Service health |
| GET | `/v1/bots` | List non-deleted bots |
| GET | `/v1/bots/{bot_id}/management` | Bot (including current owner ID), capability, account, permission and role snapshot |
| POST | `/v1/bots/{bot_id}/ownership` | Transfer bot ownership to another active Nexora user |
| POST | `/v1/bots/{bot_id}/accounts` | Add/reactivate a Rubika sender ID |
| PATCH | `/v1/bots/{bot_id}/accounts/{user_id}` | Activate/deactivate an account |
| DELETE | `/v1/bots/{bot_id}/accounts/{user_id}` | Remove an account |
| POST | `/v1/bots/{bot_id}/accounts/{user_id}/roles` | Assign/unassign a role using `enabled` |
| POST | `/v1/bots/{bot_id}/accounts/{user_id}/permissions` | Grant/revoke a direct permission using `enabled` |
| POST | `/v1/bots/{bot_id}/permissions` | Define a permission |
| DELETE | `/v1/bots/{bot_id}/permissions/{permission_key}` | Remove a permission |
| POST | `/v1/bots/{bot_id}/roles` | Create a role |
| DELETE | `/v1/bots/{bot_id}/roles/{role_key}` | Delete a role |
| POST | `/v1/bots/{bot_id}/roles/{role_key}/permissions` | Grant/revoke a role permission using `enabled` |

### Ownership transfer

Send exactly this JSON body to `POST /v1/bots/{bot_id}/ownership`:

```json
{
  "current_owner_user_id": "current-user-id",
  "new_owner_user_id": "new-user-id",
  "confirmation_bot_id": "the-exact-bot-id"
}
```

The current owner value is checked against the database inside the same transaction as the update (optimistic concurrency protection). The confirmation ID must exactly match the URL bot ID. The recipient must be an existing active user and must have fewer than 10 non-deleted bots. A successful transfer updates `bots.owner_user_id` atomically and records the previous/new owner IDs and timestamp in `bot_ownership_transfers`. The old owner immediately loses the bot from their owner-scoped bot list; the new owner sees it in theirs. Existing bot graph, credentials, runtime status, and per-bot account/role/permission configuration are preserved.

All database operations are scoped by the requested bot ID. Unknown or deleted bots are rejected. Permission enforcement still happens in BotEngine; the management API only configures the persistent records.

## Android app

Open Settings → Bot Management, enter the service URL and administrator token, then select a bot. The app can add/remove/disable accounts, grant/revoke direct permissions, assign/unassign roles, grant/revoke role permissions, define permissions, and create/delete roles. Ownership transfer requires entering the recipient's user ID, typing the exact bot ID as confirmation, and accepting a final confirmation dialog. The app stores the connection settings in its private preferences; Android backup is disabled for this app.
