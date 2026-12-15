# Nexora Admin Trigger Protocol

The hidden owner panel is configured on the graph's `trigger.message` (Start) node. The NXB package contains only the enable flag and selected panel capabilities; it never contains the owner's secret code.

## Import flow

1. The central Rubika bot receives and validates an NXB package.
2. If the Start node has `admin.enabled = true`, the central bot asks the authenticated bot owner to provide a 32–128 character URL-safe code.
3. The code is stored only as a salted scrypt hash in `bot_admin_credentials`.
4. The owner identity is the existing `bots.owner_user_id`; the code alone never grants access.
5. The published bot accepts the command only when both the sender ID matches the stored bot owner and the code hash verifies.

The temporary uploaded NXB bytes are held in a bounded in-memory import session while the owner supplies the code. If the process restarts, the file must be uploaded again.

## Version 1 command envelope

```text
[[[NX|1|ADMIN|OPEN|OWNER_CODE]]]
```

The parser requires the entire message to match the envelope. Version, namespace, action, and payload are separate fields so future actions can be added without changing the framing. Payloads are restricted to URL-safe characters. Unknown versions and ordinary messages are not interpreted as admin commands.

## Security properties

- The secret is not embedded in NXB or included in logs.
- The code is salted and hashed with scrypt; comparison uses constant-time comparison.
- Five consecutive failed attempts temporarily lock verification for that bot.
- The sender's Rubika ID must independently match `bots.owner_user_id`.
- Disabling the Start-node feature deactivates the saved code without deleting the record.
- The initial panel shell has a close action. Account, permission, and ownership controls are separate future command modules, using the extensible namespace/action registry.

The code should be long, random, and kept private. Do not send it in group chats.
