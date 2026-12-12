# Current Status

Updated: 2026-12-12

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
  - message.send_keypad
  - message.remove_keypad
  - input.capture
  - data.set_variable
  - data.set_conversation
  - data.delete_conversation
  - logic.condition
  - flow.delay
  - flow.end
- Text and numeric conditions; comparisons use Decimal for numeric operators.
- Runtime event variables include message_text, button_id, chat_id, sender_id and message_id, plus user-defined variables.
- Temporary variables are scoped to one execution. Conversation variables are scoped by bot and chat, stored in SQLite and expire by TTL (the chat wizard currently sets seven days).
- Graph repository supports draft creation/cloning, saving, validation, version publishing and immutable published versions.
- Graph authoring is performed in the NEXORA visual editor. The central Rubika bot is limited to bot management and NXB file intake.
- Editing/import requires disabling the bot first. Imported NXB drafts are tracked separately from legacy drafts; the owner explicitly publishes and activates the imported graph from the management keypad.
- The legacy graph-builder session table is retained for data compatibility but is no longer exposed in the central chat UI.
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


### Button & Event System (2026-12-12)
- The Android keypad editor persists a stable Button ID independently from its visible label and validates required IDs, identifier syntax, alignment and duplicates.
- Android emits engine contract version 5; NXB contract v5 preserves the keypad `button_ids` configuration.
- Engine validation checks one ID per button, identifier syntax, length and per-keypad uniqueness.
- `RubikaTextSender` transmits the configured ID in each Rubika Chat Keypad button's `id` field; legacy graphs retain deterministic fallback IDs.
- `ActiveBotRuntime` reads callback IDs from `NewMessage.new_message.aux_data.button_id` and forwards the value into the engine's built-in `button_id` variable.
- Offline end-to-end callback-to-condition routing is verified in CI. A real Rubika button press and physical Android UI QA remain pending.

### NEXORA package integration
- Added NXB1 binary package decoder with strict header/schema/size checks and SHA-256 verification.
- Package graphs are validated against the existing allow-listed engine registry and graph validator.
- Added in-chat .nxb file reception: Rubika file_id → secure getFile HTTPS download (2 MiB cap) → NXB checksum/schema/engine validation → owner-scoped Draft import for the selected disabled bot.
- Import never changes the active graph. Each successful import is recorded with its filename, SHA-256 digest, package size, graph counts, target version and timestamps.
- The management action "Publish and activate" validates and publishes only a version with recorded NXB provenance, then loads that exact version into the live runtime without restarting the central bot.
- Legacy drafts are never auto-published as NXB. If runtime activation fails, the new publication is rolled back and the previous published version is restored.
- Initial transport is explicit file export/import; no LAN bridge or public HTTP endpoint has been introduced.

### User-facing presentation
- Persian screen formatter with consistent titles, separators, success/warning/error messages and contextual emoji.
- The response is delivered before keypad editing; a keypad API failure is logged without causing a duplicate response through update retry.
- Main menu, help, about, bot list and management view use the common formatter.

## Verification

- Full automated suite: **142 tests passed, 0 failed** in GitHub Actions on 2026-12-12 (Python 3.12). This includes the Button ID round-trip and NXB contract-v5 tests.
- compileall -q src tests scripts: passed in GitHub Actions.
- Tests cover connection/credential safety, management, graph builder flows, graph repository/versioning, conversation state isolation, engine branching/timeouts/cancellation, validation, polling and API error sanitization.
- Live getMe has previously been verified for the central bot.
- Migrations through 009 are applied; the NXB provenance table is present and the live database passes SQLite integrity and foreign-key checks. The existing bot and its published/draft versions were preserved.
- The central polling process was restarted with the latest code and its single process chain was verified.
- The latest graph-builder changes are automated-test verified; manual visual acceptance in the Rubika chat remains outstanding.
- Button ID callback-to-condition routing passes the offline ActiveBotRuntime integration test. A customer bot has not yet been activated and tested end-to-end with a real user-owned token.

## Known limitations / next work

- Visual graph editing is provided by NEXORA; the central bot is management and file intake only.
- No wait-for-reply/resume node, scheduled triggers, reusable subflows or template marketplace yet.
- Template button currently explains that the template library is not connected.
- Token handoff is local Windows DPAPI only and not end-user self-service.
- Inline Keypad requires the separate HTTPS Webhook receiver.
- Persistent job queue, restart recovery, rate-limit policy and controlled multi-token live testing remain open.
