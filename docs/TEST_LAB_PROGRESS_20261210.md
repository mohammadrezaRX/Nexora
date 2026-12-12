# Nexora Test Lab — implementation progress

Updated: 2026-12-12

## Engine-side Preview core

The Python runtime contains \`src/engine/test_lab.py\`.

- Preview sessions execute the existing production \`BotEngine\`; no second graph interpreter was introduced.
- Each session receives unique bot, chat and sender IDs. Conversation, user and bot scopes are isolated from production bots and other preview sessions.
- \`InMemoryPreviewState\` implements the engine's conversation-state operations without writing to production SQLite.
- \`PreviewSessionManager.create_from_nxb()\` decodes and validates an NXB package before creating a preview.
- \`submit_message()\` accepts text or a Button ID and returns output events plus the production engine's node-level execution trace.
- The recording sender captures text, keypad, keypad removal, keypad labels and stable button IDs. It never calls Rubika.
- \`reset()\` clears preview message history, trace history and in-memory scoped variables.
- \`variable_snapshot()\` exposes separate preview conversation, user and bot scopes.

## Authenticated local Preview bridge

The Engine branch contains:

- \`src/engine/test_lab_bridge.py\`: local HTTP API backed by \`PreviewSessionManager\` and the production \`BotEngine\`.
- \`scripts/run_test_lab.py\`: console launcher with a temporary generated Bearer token when \`NEXORA_TESTLAB_TOKEN\` is not set.
- API operations:
  - \`GET /v1/health\`
  - \`POST /v1/sessions\` — validated NXB snapshot
  - \`POST /v1/sessions/{id}/messages\` — text and/or \`button_id\`
  - \`POST /v1/sessions/{id}/reset\`
  - \`GET /v1/sessions/{id}/state\`
  - \`DELETE /v1/sessions/{id}\`

Network boundary:
- Loopback \`127.0.0.1\` is the default.
- LAN access requires \`--allow-lan\` and a specific private/link-local IPv4 bind address.
- Public IP binding, IPv6 and \`0.0.0.0\` are rejected.
- Requests require a 32+ character ASCII Bearer token.
- Request bodies and tokens are not written to server logs.
- The service has no Rubika API client, production credentials, SQLite production-state access, publish or activation operation.

## Android-side source implementation

The APK branch now contains \`app/src/main/java/com/azrael/nexora/TestLabActivity.java\`.

Implemented in source:
- Added a Persian Test Lab action to the editor bottom bar.
- The editor validates the current graph and compiles an NXB snapshot before opening Test Lab.
- The snapshot is transferred through a private app-cache file, not a large Intent extra; the Activity validates the cache path and removes the file when the screen finishes.
- The Test Lab screen provides local-service URL and Bearer-token settings.
- Android accepts only loopback, localhost, private IPv4 or link-local IPv4 endpoints; public Internet URLs are rejected.
- The chat UI sends text turns to the local bridge and renders engine text outputs.
- Keypad events render as interactive buttons; each tap submits the button's stable ID, not its visible label.
- A reset action clears the isolated Preview session.
- A per-turn trace panel shows the node IDs, node kinds, step statuses and execution result.
- Session cleanup is requested when the Test Lab Activity closes.
- The Activity is non-exported. The app has Internet permission and cleartext support only for the local/private connection path validated in code.

## Running the local service

From the Engine project root on Windows:

\`\`\`powershell
py .\\scripts\\run_test_lab.py
\`\`\`

Copy the temporary Bearer token printed by the service into Nexora's Test Lab connection settings. For a service running on the same Android device, use:

\`\`\`text
http://127.0.0.1:8765
\`\`\`

For a service running on a Windows PC, use the PC's private Wi-Fi IPv4 address from \`ipconfig\`. Bind to that exact address, for example:

\`\`\`powershell
py .\\scripts\\run_test_lab.py --host 192.168.1.10 --allow-lan
\`\`\`

Replace \`192.168.1.10\` with the actual private IPv4 address assigned to the PC. In Nexora, enter \`http://192.168.1.10:8765\` and the generated token. Keep both devices on a trusted private network. Do not use \`0.0.0.0\` or port-forward this service.

## Automated verification

Latest Engine workflow:
[Engine Tests — run 48971537966](https://github.com/mohammadrezaRX/Nexora/actions/runs/48971537966)

- Python 3.12 setup: passed.
- \`python -m compileall -q src tests scripts\`: passed.
- Full Python test suite: **150 passed, 0 failed**.
- Tests cover production-engine Preview, independent sessions, reset, Button ID Preview, local API authentication, NXB upload/validation, normal text turn, keypad ID round trip, trace response, session closure, public-IP rejection, \`0.0.0.0\` rejection and token validation.

## Not yet verified — do not treat as complete

1. **Android APK build:** the latest Android source, including the Test Lab variable inspector and Trace-to-Canvas return path, built successfully in APK workflow run 48986938462. The Debug APK artifact is available in that run.
2. **Physical Android QA:** installation, touch/layout checks and physical-device visual acceptance have not yet been performed.
3. **Local/LAN phone-to-PC acceptance:** the local bridge is CI-tested, but an actual phone-to-PC connection has not yet been tried.
4. **Files and media:** preview file storage and image/audio/document attachment simulation are not implemented.
5. **Execution Trace integration:** trace is displayed in the chat panel, but tapping a trace row does not yet highlight its node in \`GraphCanvasView\`.
6. **Live Test:** real Rubika bot tests remain a separate future feature. Preview cannot publish, activate or send real Rubika messages.

## Architecture constraints

- Preview and production continue to call the same \`BotEngine.execute()\` implementation.
- Preview never uses production bot IDs, state, live sender, credentials or file store.
- Android submits an immutable validated NXB snapshot rather than interpreting the editable graph itself.
- Preview is offline with respect to Rubika and public services. A same-device loopback or explicitly configured trusted private-LAN link is used only to reach the Python Engine process.
- Live Test must remain a separate, explicitly confirmed mode.
