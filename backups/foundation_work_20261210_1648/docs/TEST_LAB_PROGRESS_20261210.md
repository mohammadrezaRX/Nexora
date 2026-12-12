# Nexora Test Lab — implementation progress

Date: 2026-12-10

## Implemented: production-engine preview session core

The Rubika Bot Builder runtime now contains `src/engine/test_lab.py`.

- Preview sessions execute the existing production `BotEngine`; no second graph interpreter was introduced.
- A preview session receives a unique bot ID, chat ID, and sender ID. This isolates conversation-, user-, and bot-scoped variables from production bots and from other preview sessions.
- `InMemoryPreviewState` implements the conversation-state operations used by the engine without writing preview state to the production SQLite database.
- `PreviewSessionManager.create_from_nxb()` decodes an NXB package through the existing NXB decoder and creates a preview session from the resulting `BotDefinition`.
- `submit_message()` accepts text or a button ID, executes the graph, and returns captured outgoing messages plus the production engine's node-level execution trace.
- The preview sender captures text, keypad, and keypad-removal output locally. It does not call the Rubika API.
- `reset()` clears the session's message history, trace history, and all in-memory scoped variables.
- `variable_snapshot()` exposes separate conversation, user, and bot scopes for a future inspector UI.

## Automated verification

- New tests: `tests/test_test_lab.py` (4 tests).
- Verified production-engine execution and trace capture.
- Verified button IDs enter the normal `BotEngine` execution path.
- Verified two preview sessions have independent identities and state.
- Verified reset clears state, messages, and turn history.
- Full runtime suite: **129 tests passed, 0 failures**.
- `python -m compileall -q src tests` completed successfully.

## Not yet implemented — do not treat as complete

1. Android Test Lab chat screen and its connection settings.
2. Authenticated local/LAN API bridge between the Android editor and the Python runtime.
3. NXB snapshot upload from the editor to the preview service.
4. Interactive keypad controls and file/image/audio attachment simulation in Android.
5. Clickable trace-to-node highlighting in GraphCanvasView.
6. Preview file store and safe file send/receive simulation.
7. Live Test adapter for a controlled Rubika test chat.

The current work is the execution/session foundation only. It is not yet a user-accessible Test Lab screen, and no APK was rebuilt for this backend-only change.

## Architecture constraints

- Preview and production must continue to call the same `BotEngine.execute()` implementation.
- Preview must never use a production bot ID, production chat state, live Rubika sender, or production file store.
- Live Test must remain a separately confirmed mode; Preview must never publish or activate a bot.
- The Android editor should submit a validated NXB snapshot rather than relying on a parallel interpretation of the editable graph.
