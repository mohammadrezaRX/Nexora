# NEXORA Development Status

Updated: 2026-12-08

## Current Android editor milestone

- Native Android editor is arranged around a full-screen graph workspace.
- The graph canvas uses a full-viewport grid with major/minor lines, colored node cards, curved connections and Persian right-to-left labels.
- One-finger dragging moves nodes or pans the canvas; two-finger pinch zooms around the gesture focus. Plus/minus and fit-to-content controls are also available.
- The block palette opens as a side drawer, leaving most of the screen for the graph.
- Double-tapping a node opens its edit/delete menu. The start block is protected from deletion.
- Internal node IDs and raw block-kind codes are not shown on graph cards.
- The application label and user-facing editor controls are Persian. The settings menu includes light/dark mode, save, open and export.
- Condition operators are presented as Persian choices: equality, inequality, contains, does-not-contain, starts/ends-with, empty/not-empty and numeric comparisons.
- Condition groups support two to eight conditions with an all-conditions (AND) or any-condition (OR) mode. Each condition can invert its result; this is represented by swapping graph outputs, so the existing runtime contract does not need a new operator.
- Single conditions produce explicit true/false branches. Group conditions expand into a connected decision chain with two response branches.
- Blocks can be edited and deleted. Deleting a normal action bypasses it where possible; deleting a condition closes its incoming path and prunes unreachable branch nodes. Graph mutations roll back if validation fails.
- Save/open editable .nexproj projects and compile/export .nxb packages remain available.

## Build and verification

- Debug APK: D:\NEXORA\build\NEXORA-debug.apk
- APK size at last build: 49,562 bytes.
- Package ID: com.azrael.nexora; version 0.1.0.
- minSdk 23, targetSdk 36, compileSdk 36.
- APK signature verified with v1, v2 and v3 schemes.
- Launcher label verified as Persian: نکسورا.
- Existing engine test suite: 75 passed, 0 failed.
- Engine source, runtime, polling code and database schema were not changed during this UI milestone.

## Integration boundary

- NEXORA exports a .nxb file.
- The local engine importer validates it and writes to the selected disabled bot's Draft through SQLiteGraphRepository.
- The package does not contain a bot token, owner ID or bot ID.
- Import does not publish or activate a bot.
- The existing Rubika polling/runtime remains unchanged.
- No LAN bridge or public HTTP endpoint exists yet; file export/import is the current transfer path.

## Remaining work

- Physical Android device test and visual QA on different phone sizes and Android versions (ADB currently reports no connected device).
- Direct paired connection to the host engine.
- Project library/list and autosave.
- Advanced graph editing beyond the current condition-group and linear-action operations, such as arbitrary multi-way routing and reusable subflows.
- Release signing and store packaging.
