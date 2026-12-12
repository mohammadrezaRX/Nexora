# NEXORA Development Status

Updated: 2026-12-08 20:40

## Current Android editor milestone

- Native Android editor is arranged around a full-screen graph workspace.
- The graph canvas now layers a real tiled alpha-grain PNG texture, a fine dotted lattice, major/minor grid lines and a soft radial workspace wash; node cards use layered glass-like surfaces and native glyph tiles.
- Graph connections use curved Bézier paths with a subtle animated dash flow; selected nodes receive a restrained animated glow. Animators stop when the canvas detaches.
- The header uses a vector brand mark. The block drawer uses vector category icons, gradient cards, depth, and eased slide/fade transitions.
- Form fields, settings dialogs, status strip, buttons and bottom bar use a consistent rounded gradient surface system.
- The editor remains Persian and right-to-left. Light/dark themes, project save/open and NXB export remain available.
- The keypad palette now contains “نمایش صفحه‌کلید” and “حذف صفحه‌کلید”. The first configures a Rubika reply keyboard with 1–8 rows, up to 4 buttons per row and 20 buttons total.
- Settings now include a reusable human-support operator destination (chat ID and authorized sender ID). The handoff block uses those saved values as defaults; they remain editable per block.
- Existing condition groups, ticket support, input capture, node editing and graph routing remain available.
- NEXORA now emits engineContractVersion 4 and still opens project files targeting contracts 2 and 3.

## Build and verification

- Debug APK: D:\NEXORA\build\NEXORA-debug.apk
- Latest APK size: 82,997 bytes.
- Package ID: com.azrael.nexora; version 0.1.0.
- minSdk 23, targetSdk 36, compileSdk 36.
- APK signature verified with v1, v2 and v3 schemes.
- Android Java compilation and resource packaging succeeded.
- Rubika Bot Builder source compileall succeeded.
- Engine/runtime/import/API test suite: 97 passed, 0 failed; Python compileall succeeded.
- ADB currently reports no connected Android device, so installation and on-device visual QA are pending. Final APK SHA-256: 7136866F4980C681A069A12A9D534145D5265D9D4058C2F4F3AF2ECEA11787A4.

## Engine integration

- Contract v4 adds message.send_keypad and message.remove_keypad.
- Runtime sends a Rubika sendMessage payload with chat_keypad_type=New and removes it through editChatKeypad with chat_keypad_type=Remove.
- NXB importer continues to accept contract versions 2 and 3 and now accepts 4.
- The central polling/runtime process was not restarted during this work; existing running bots were not interrupted.
- Database schema and existing ticket data were not changed.

## Remaining work

- Re-run the complete engine tests after contract-v4 coverage is added.
- Verify keypad payloads against a live Rubika bot/chat.
- Install and visually inspect the APK on an Android device; check compact and large screen layouts.
- Test the operator destination workflow with a real operator account.
- Project library/list and autosave.
- Advanced graph editing beyond the current condition-group and linear-action operations, such as arbitrary multi-way routing and reusable subflows.
- Release signing and store packaging.
