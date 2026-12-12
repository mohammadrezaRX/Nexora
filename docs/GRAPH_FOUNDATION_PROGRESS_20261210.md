# Graph Foundation — Progress 2026-12-10

## Applied changes

- Added output-aware insertion targets to GraphDocument.
- Tapping a branch output on GraphCanvasView selects that exact route for the next inserted block.
- If the selected output has no target yet, insertion creates a temporary flow.end anchor and replaces it with the new block.
- Dragging an output onto another node input reconnects that output.
- Dragging a connected output onto empty canvas disconnects that edge; the detached downstream graph is retained as an editable draft.
- Added validation for source/target existence, valid source output keys, and rejection of connections back into trigger.message.
- Adjusted multi-output port positions to distribute evenly inside the node card; the previous formula could place the fourth output outside the card.
- Connected the new output-selection interaction to the Android editor status text.

## Backup

- Android source and build configuration: D:\NEXORA\backups\foundation_work_20261210_1648
- Runtime source, tests, scripts, docs, and SQLite online backup: D:\Rubika Bot Builder\backups\foundation_work_20261210_1648
- Previous APK copied before rebuilding: D:\NEXORA\backups\foundation_work_20261210_1648\NEXORA-debug-before-graph-change.apk

## Verification

- Python runtime tests: 129 passed, 0 failures.
- Python compileall for src, tests, scripts: passed.
- Android SDK build: BUILD SUCCESS.
- New APK: D:\NEXORA\build\NEXORA-debug.apk
- APK size: 362,326 bytes.
- APK signature verification: v1, v2, and v3 true.

## Not yet verified

- Android UI/touch interaction has not been tested on a physical phone in this step.
- No Android unit test suite currently exercises GraphDocument/GraphCanvasView.
- Detached/unreachable nodes are preserved, but a full visual warning/highlight for them is still pending.
- The variable/type registry is not yet a unified central schema.
- The Android Test Lab screen and authenticated local bridge to the Python preview runtime are still unimplemented.
- Offline Preview has not yet been tested end-to-end on Android.

## Next implementation order

1. Add clear detached-node warnings and complete graph QA.
2. Finish central variable/type definitions and validation.
3. Verify the complete button-ID/keypad/callback path.
4. Implement Android Test Lab chat and local offline bridge.
5. Connect execution trace to graph-node highlighting.
