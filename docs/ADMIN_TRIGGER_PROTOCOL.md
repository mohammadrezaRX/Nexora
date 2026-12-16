# Nexora Admin Trigger and Owner Panel

The hidden owner panel is configured on the graph's `trigger.message` (Start) node. The NXB package contains only the enable flag and selected panel capabilities; it never contains the owner's secret code.

## Import and activation

1. The central Rubika bot receives and validates an NXB package.
2. If the Start node has `admin.enabled = true`, the central bot asks the authenticated Bot Builder owner to provide a 32–128 character URL-safe code.
3. The code is stored only as a salted scrypt hash in `bot_admin_credentials`.
4. The owner identity is the existing `bots.owner_user_id`; the code alone never grants access.
5. The published bot accepts the command only when the sender ID matches the stored bot owner and the code hash verifies.

The temporary uploaded NXB bytes are held in a bounded in-memory import session while the owner supplies the code. The setup session expires after ten minutes and is held in bounded in-memory storage. If the central process restarts or the setup expires, the file must be uploaded again.

## Version 1 command envelope

Open the owner panel:

```text
[[[NX|1|ADMIN|OPEN|OWNER_CODE]]]
```

Accept a transfer addressed to this Rubika ID:

```text
[[[NX|1|OWNER|ACCEPT|TRANSFER_TOKEN]]]
```

The parser requires the entire message to match the envelope. Version, namespace, action, and payload are separate fields. A registry dispatches parsed commands to feature modules; future commands can be registered without changing the parser or message framing. New commands default to owner-only private-chat authorization. Only commands explicitly registered with the target policy may be handled by another account, and their handler must verify the target-bound token. Payloads are restricted to URL-safe characters. Unknown versions and ordinary messages are not interpreted as admin commands.

## Owner panel capabilities

Available buttons are determined by the Start-node feature selections:

- **Accounts:** add an account by Rubika sender ID, list accounts, remove an account, and activate/deactivate it.
- **Permissions:** grant or revoke a direct permission for an account. Permission keys are automatically registered from published `logic.condition` blocks with `condition_type = "permission"`.
- **Roles:** create and delete roles, assign or remove roles from accounts, and grant or revoke permissions on roles.
- **Owner transfer:** the current owner creates a time-limited, one-time transfer token bound to the target Rubika ID. The target must send the acceptance command from their own private chat with the bot. Until acceptance, the current owner can cancel the pending request from the panel; a cancelled token can no longer be accepted. Transfer updates `bots.owner_user_id` and rotates the admin code in one database transaction. The new owner receives a newly generated code once; the previous code stops working.

Panel sessions are stored per bot, private chat, and owner ID. They expire after 15 minutes of inactivity. Group chats are not accepted for owner commands or panel operations.

## Security properties

- The secret is not embedded in NXB or included in application logs.
- The owner code is salted and hashed with scrypt; comparison uses constant-time comparison.
- Five consecutive failed code attempts temporarily lock verification for that bot; the lock expires after five minutes.
- Sender identity is checked independently of the secret. Knowing a code or transfer token from another Rubika account is insufficient.
- A transfer token is hashed at rest, expires after 24 hours, is bound to the target ID, and can be accepted only once.
- Ownership transfer invalidates panel sessions and rotates the owner code atomically.
- Disabling the Start-node feature deactivates the saved code without deleting the record, including when a new published version is loaded.
- Account, role, and permission data are stored separately from NXB. Removing a block or capability does not delete the persisted data.
- After completing a form action, the session returns to its section menu; it does not keep interpreting unrelated follow-up messages as repeated form input.

Use a long, random code and keep it private. Do not send owner codes or transfer tokens in group chats.
