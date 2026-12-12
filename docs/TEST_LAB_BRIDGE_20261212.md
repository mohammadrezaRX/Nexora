# NEXORA Test Lab — Local Bridge and Android Chat
Date: 2026-12-12

## Architecture

The Test Lab Preview path is split into three parts:

1. **Android editor** validates the current graph and compiles an immutable NXB snapshot into a private cache file.
2. **Local Preview bridge** accepts that NXB snapshot over an authenticated HTTP connection on loopback or a specifically selected private IPv4 interface.
3. **Production BotEngine** executes each preview turn through \`PreviewSessionManager\` and the same \`BotEngine.execute()\` used by normal runtime. It does not use a second graph interpreter.

Preview sessions receive unique bot/chat/sender identities and an in-memory conversation-state store. They do not use production SQLite state, production bot tokens, the live Rubika adapter, or publish/activation operations.

## Engine-side implementation

- \`src/engine/test_lab.py\` remains the isolated Preview session core.
- The Preview sender now preserves both keypad labels and stable button IDs.
- \`src/engine/test_lab_bridge.py\` provides the authenticated local HTTP API.
- \`scripts/run_test_lab.py\` starts the service and generates a temporary random Bearer token if \`NEXORA_TESTLAB_TOKEN\` is not set.
- The service has no Rubika API client and no production bot lifecycle operations.

## API

All endpoints require \`Authorization: Bearer <token>\`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | \`/v1/health\` | Check that the local Preview service is ready |
| POST | \`/v1/sessions\` | Upload an NXB snapshot as \`application/octet-stream\` and create an isolated session |
| POST | \`/v1/sessions/{id}/messages\` | Submit \`{ "text": "...", "button_id": "..." }\` and receive output events plus trace |
| POST | \`/v1/sessions/{id}/reset\` | Clear message history, trace and in-memory state |
| GET | \`/v1/sessions/{id}/state\` | Read the preview-only conversation/user/bot variable snapshot |
| DELETE | \`/v1/sessions/{id}\` | Close the preview session |

The API returns output event kinds for text, keypad and keypad removal. Keypad events include parallel \`rows\` and \`button_ids\` arrays. The Android UI sends the selected ID back as \`button_id\`, not the visible label.

Request limits:
- NXB body: package format maximum plus the 42-byte header.
- JSON turn body: 16 KiB.
- User message: 4096 characters.
- Button ID: 64 characters and must pass the same identifier validation as the Preview session.

## Network and authentication boundary

- Default bind: \`127.0.0.1:8765\`.
- Loopback binding requires no LAN option.
- LAN binding requires \`--allow-lan\` and a specific private or link-local IPv4 address.
- Public IPv4 addresses, unspecified \`0.0.0.0\`, IPv6 binds and arbitrary hostnames are rejected.
- The bridge uses a minimum 32-character ASCII Bearer token compared with constant-time comparison.
- Request bodies and Bearer tokens are not written to server logs.
- The Android settings accept only \`localhost\`, loopback, private or link-local IPv4 addresses. Public Internet URLs are rejected.
- HTTP is used only for the local/private connection. Do not port-forward this service or use it on an untrusted network.

## Run the Preview service

From the Engine project root on Windows:

\`\`\`powershell
py .\\scripts\\run_test_lab.py
\`\`\`

The service prints a temporary Bearer token once. Enter that token in Nexora's Test Lab connection settings. The default Android URL is:

\`\`\`text
http://127.0.0.1:8765
\`\`\`

When the Python service runs on a separate Windows PC, find that PC's Wi-Fi IPv4 address with \`ipconfig\`, then bind specifically to that private address, for example:

\`\`\`powershell
py .\\scripts\\run_test_lab.py --host 192.168.1.10 --allow-lan
\`\`\`

Replace the example address with the actual private IPv4 address assigned to the PC. In Nexora, enter \`http://192.168.1.10:8765\` and the token printed by the service. Both devices must be on the same trusted private network. Do not use \`0.0.0.0\`.

## Android-side source implementation

The APK source now includes:
- \`TestLabActivity.java\`: Persian chat-style Preview screen, local connection settings, text input, interactive keypad, reset and per-turn trace display.
- A Test Lab action in the editor bottom bar.
- NXB snapshot creation from the current validated graph.
- A private cache-file handoff to the Activity, avoiding a large Intent extra.
- An internal (non-exported) Activity.
- The Android Internet permission and cleartext support needed for HTTP to a local/private endpoint. The app code independently validates that the configured host is loopback/private/link-local.
- Session deletion when the screen closes and snapshot cleanup when the Activity finishes.

The UI currently displays trace node IDs and statuses. Click-to-highlight graph nodes is not implemented yet.

## Automated verification

GitHub Actions:
[Engine Tests — run 48971537966](https://github.com/mohammadrezaRX/Nexora/actions/runs/48971537966)

- Python 3.12 setup: passed.
- \`python -m compileall -q src tests scripts\`: passed.
- \`python -m unittest discover -s tests -v\`: **150 tests passed, 0 failed**.
- Coverage includes NXB session creation, authenticated health check, normal text turn, output trace, keypad ID round trip, invalid NXB rejection, session close, public-IP rejection, all-interface bind rejection and token validation.

## Not yet verified

- The Android source changes have not yet been compiled into a new APK by the GitHub APK workflow.
- No physical Android installation, visual QA or real local/LAN phone-to-PC connection test has been performed.
- File/image/audio simulation and preview file storage are not implemented.
- Clickable Execution Trace-to-GraphCanvasView node highlighting is not implemented.
- Live Test against a real Rubika bot remains a separate future feature and is not part of Preview.

The Python bridge is CI-verified. Android build/device acceptance remains the next verification gate.
