# Current Status

Updated: 2026-12-08

## Implemented

### Central bot and bot lifecycle
- Central Rubika API client: getMe, getUpdates, sendMessage, Chat Keypad operations.
- SQLite migrations for users, bots, versions, graph nodes/edges, polling offsets, processed updates, bot creation/management sessions, credentials, execution traces and graph-builder sessions.
- Persian central menu, help/about screens, contextual keypads and owner-scoped bot list.
- Create-bot wizard stores the display name and creates an awaiting-token draft.
- Token is not accepted in chat. Local CLI uses hidden input, validates through getMe, encrypts through Windows DPAPI and stores only a credential ID in SQLite.
- Per-owner rename, activation/deactivation and confirmed deletion with runtime/vault cleanup.
- Activation requires a published version and a valid credential.
- Chat Keypad is active; Inline Keypad waits for an HTTPS Webhook receiver.

### Bot Engine and graph authoring
- Allow-listed graph interpreter; no Python, shell, eval, arbitrary imports, unrestricted SQL or filesystem access.
- Built-in blocks:
  - trigger.message
  - message.send_text
  - data.set_variable
  - data.set_conversation
  - data.delete_conversation
  - logic.condition
  - flow.delay
  - flow.end
- Text and numeric conditions; comparisons use Decimal for numeric operators.
- Runtime placeholders include message_text, chat_id, sender_id, message_id and user-defined variables.
- Temporary variables are scoped to one execution. Conversation variables are scoped by bot and chat, stored in SQLite and expire by TTL (the chat wizard currently sets seven days).
- Graph repository supports draft creation/cloning, saving, validation, version publishing and immutable published versions.
- Central chat-based Graph Builder supports reply text, equality/contains conditions with true/false reply branches, temporary variables, persistent conversation variables, memory deletion, bounded delay, preview and publish.
- Editing requires disabling the bot first. Publishing leaves it disabled; owner explicitly activates it afterward.
- One active Graph Builder session per bot prevents concurrent lost updates.
- Validator checks node types/configuration, required outputs, edge targets, reachability and acyclic structure.

### Runtime, safety and observability
- Execution context is created independently per update.
- Limits: 500 graph nodes, 500 steps, 30 seconds total execution, 10 seconds per send, 5 seconds per delay and 4096 characters per outgoing text.
- Blank output after variable expansion is rejected; outgoing text is normalized and stripped of control characters while preserving line breaks.
- Invalid stored graphs return controlled failures. Malformed stored JSON or adapter exceptions do not crash the Polling coordinator.
- Cancellation is propagated and the current node is recorded with EXECUTION_CANCELLED.
- Execution metadata and per-node trace omit message text and variable values.
- Polling supports per-bot sequential processing, dynamic register/unregister and persistent offsets/deduplication.
- Each active customer bot is routed to its own API client and Engine; own messages are ignored.

### NEXORA package integration
- Added NXB1 binary package decoder with strict header/schema/size checks and SHA-256 verification.
- Package graphs are validated against the existing allow-listed engine registry and graph validator.
- Added a local importer command that saves packages only into an owner-scoped Draft for a disabled bot.
- Import never publishes or activates a bot; the existing central workflow remains authoritative.
- Initial transport is explicit file export/import; no LAN bridge or public HTTP endpoint has been introduced.

### User-facing presentation
- Persian screen formatter with consistent titles, separators, success/warning/error messages and contextual emoji.
- The response is delivered before keypad editing; a keypad API failure is logged without causing a duplicate response through update retry.
- Main menu, help, about, bot list, management view and Graph Builder use the common formatter.

## Verification

- Full automated suite: **75 tests passed, 0 failed** (70 existing + 5 NXB package/import tests).
- compileall -q src scripts tests: passed.
- Tests cover connection/credential safety, management, graph builder flows, graph repository/versioning, conversation state isolation, engine branching/timeouts/cancellation, validation, polling and API error sanitization.
- Live getMe has previously been verified for the central bot.
- Migration 007 was applied after creating data/botbuilder.before_graph_builder_20261207.sqlite3; backup and live database integrity checks passed, and the bot count/status/credential-reference count were preserved.
- The central polling process was restarted with the latest code and its single process chain was verified.
- The latest graph-builder changes are automated-test verified; manual visual acceptance in the Rubika chat remains outstanding.
- A customer bot has not yet been activated and tested end-to-end with a real user-owned token.

## Known limitations / next work

- Chat-driven wizard is the current graph editor; visual drag/drop Canvas and a web panel remain future work.
- No wait-for-reply/resume node, user-bot keypads, media/files, scheduled triggers, bounded loops, reusable subflows or template marketplace yet.
- Template button currently explains that the template library is not connected.
- Token handoff is local Windows DPAPI only and not end-user self-service.
- Inline Keypad requires the separate HTTPS Webhook receiver.
- Persistent job queue, restart recovery, rate-limit policy and controlled multi-token live testing remain open.
