# NEXORA Development Status

Updated: 2026-12-14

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
- NEXORA now emits engineContractVersion 6 and opens compatible project contracts 2 through 6.

## Build and verification

- Debug APK: D:\NEXORA\build\NEXORA-debug.apk
- Latest verified APK size: 1,365,918 bytes (GitHub Actions build, 2026-12-12).
- Package ID: com.azrael.nexora; version 0.1.0.
- minSdk 23, targetSdk 36, compileSdk 36.
- APK signature verified with v1, v2 and v3 schemes.
- Android Java compilation and resource packaging succeeded.
- Rubika Bot Builder source compileall succeeded.
- Engine/runtime/import/API test suite: 97 passed, 0 failed; Python compileall succeeded.
- The GitHub Actions Debug build is successful, but no physical Android installation, touch test or device QA has yet been recorded. The current build artifact is attached to workflow run 48986528165.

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

## Editor stability and authoring update (2026-12-12)

- Repeat and While blocks now have edit forms; iteration counts and While variable/operator/value/safety limit can be changed after insertion.
- Added the numeric variable-operation block: set, increment, decrement, add, subtract, multiply and divide. It targets an existing number variable and retains its temporary, conversation, user or bot scope. The operand accepts a numeric literal or one complete numeric variable reference such as {{step}}; text variables and malformed references are rejected.
- The APK graph contract is version 6; older project contracts 2–5 remain accepted. NXB v6 is compatible with the Engine branch's version-6 decoder.
- Detached nodes are identified from entry-node reachability, highlighted on Canvas and included in a status warning. These nodes are not included in executable package output.
- Test Lab shows scoped variable snapshots. Each trace row has a «روی گراف» action that returns to the editor and focuses the corresponding node.
- Added Undo/Redo history (up to 50 graph snapshots), automatic draft recovery, and a local Projects manager with list/save/open/copy/rename/delete, sorted by most recent use.
- The node Edit/Delete menu now uses Nexora-styled action rows rather than the basic Android item list.
- Added .github/workflows/build-apk.yml to build and verify the Debug APK on Windows.

### Latest verification

- Engine branch: 156 automated tests passed, including nested Repeat, While with a mutable Counter, arithmetic using a second numeric variable reference, persisted conversation values and division-by-zero handling.
- APK branch: latest workflow run [48987480142](https://github.com/mohammadrezaRX/Nexora/actions/runs/48987480142) succeeded on commit 71328326b17e1acf493e07c273b52121058dbd0c.
- Android resource compilation, Java compilation, DEX conversion, APK packaging, zipalign and signing succeeded. APK signature verification passed for v1, v2 and v3.
- Artifact: NEXORA-debug-apk, APK size 1,365,918 bytes. Physical-device installation and manual UI/gesture QA remain outstanding.



## Editor V2 interaction pass (2026-12-13)

- Canvas supports a dedicated group-selection mode. Dragging over empty canvas creates a marquee selection; dragging any selected node moves the selected group together. The selection remains active after the move so the group can be laid out or edited again.
- Group-selection tools include transactional duplicate/delete, six alignment modes, and horizontal/vertical spacing distribution. Group deletion requires explicit confirmation and preserves the start trigger.
- Group duplication preserves connections whose source and target are both inside the selection. Connections crossing the selection boundary are omitted; copied groups remain detached from the trigger until explicitly connected.
- Optional grid snapping places a moved node or group on the nearest canvas grid point while preserving relative positions inside the group. The preference is stored locally.
- Selecting an edge exposes direct actions to insert a block into that exact route or disconnect it. Disconnecting preserves the downstream graph as an editable draft.
- If Android cancels a drag, uncommitted node/group movement is reverted. Starting a pinch gesture while moving a node commits the visible move before changing gesture modes.
- Undo/Redo preserves the current zoom and pan during normal history restoration. The canvas only refits if the restored graph is entirely outside the viewport.
- Detached-node diagnostics are refreshed after Undo/Redo.
- Insertion before an explicit end node with multiple incoming routes is rejected unless a single incoming edge is selected, preventing accidental branch merging.
- Single-node duplication and group duplicate/delete/layout operations use transactional rollback when validation fails.

### Latest Editor V2 verification

- GitHub Actions run [49121126298](https://github.com/mohammadrezaRX/Nexora/actions/runs/49121126298) completed successfully on commit `2c3f3b20e5bbd7d3110b2e39d3e46bf6364d3551`.
- Android resources and Java sources compiled; the Debug APK was packaged and verified with APK signature schemes v2 and v3.
- Artifact: `NEXORA-editor-v2-debug-apk`, 1,379,529 bytes.
- Physical-device installation, touch testing, and visual QA have not yet been recorded. This remains an experimental Editor V2 build, not a final release.


## Editor V2 form and node-clarity pass (2026-12-13)

- Form dialogs now use persistent field labels, consistent input padding, accessible content descriptions and label associations. Field titles no longer disappear when values are prefilled.
- Long forms are height-capped and scrollable; the dialog adjusts for the on-screen keyboard. Save-time validation errors appear inside the form rather than only as a transient toast.
- Added collapsible advanced sections and conditional field visibility. Input-capture and variable forms keep their core controls visible while less-used settings remain grouped.
- Input capture exposes supported text/number/choice modes, button-ID input, optional prompt sending, character limits, numeric lower/upper bounds, choices, invalid-response text and retention. Unsupported `max_attempts` was deliberately removed because the current runtime contract does not implement it.
- Numeric keyboards are selected for numeric limits, arithmetic operands, delay values and numeric condition/While comparisons. Operators that do not need a comparison value hide that field.
- Variable creation/editing now uses a boolean picker for true/false, a numeric keyboard for numeric values, context-aware advanced retention controls and correct Persian boolean previews.
- Variable setting, arithmetic, conversation-memory save and conversation-memory delete nodes now have distinct titles, colors and vector-like canvas glyphs. The obsolete `data.record` block remains compatibility-only and is marked as a legacy node rather than exposed as a new editor action.
- File project import/library handlers were checked against the prior successful source and restored after a form refactor removed them. The file library, bounded file reader and import path remain intact.
- Engine code and the NXB package contract were not changed during this pass.

### Latest Editor V2 verification

- GitHub Actions run [49126329075](https://github.com/mohammadrezaRX/Nexora/actions/runs/49126329075) completed successfully on commit `3dd181d68fe8c1ac7caea12a47c6dc461f17b111`.
- Android resources and Java sources compiled; the Debug APK was packaged and signature-verified with APK schemes v2 and v3.
- Artifact: `NEXORA-editor-v2-debug-apk`, 1,383,171 bytes. Expiry: December 27, 2026.
- Physical-device installation, touch testing, and visual QA have not yet been recorded. This remains an experimental Editor V2 build, not a final release.



## Editor repair and keypad-privacy pass (2026-12-14)

- Added separate structural validation for editor deletion operations. Single and group deletion now protect graph topology and node configuration, but do not roll back because of unrelated missing-variable, type or scope errors.
- Full semantic variable validation remains enabled for package export. A broken variable reference can therefore be repaired in the editor, while an invalid executable graph is still rejected at export.
- Duplicate variable declaration checks now ignore detached nodes, since detached nodes are not part of the executable graph.
- Variable pickers now offer variables from the entry-reachable graph only. This prevents selecting a variable that exists on the canvas but is not connected to the bot's start path.
- Keypad display labels remain in `rows`; generated internal button IDs remain in `button_ids`. The ID editor field is hidden and IDs are generated internally. The system variable picker uses friendly Persian labels instead of exposing internal field names.
- The NXB schema and runtime/Engine source were not changed. The actual incoming-message mapping for reply-keypad taps still needs verification in the separate Bot Engine: visible button text should populate the message-text input, while the platform button ID should populate the internal button-ID variable.


## Variable repair and hidden keypad IDs pass (2026-12-14)

- Added structure-only graph validation for editor deletion operations. Single and group deletion no longer roll back merely because a remaining node references an undefined variable; full semantic variable validation remains enabled for project validation and NXB export.
- Repeated assignments/initializations of the same variable across reachable branches are accepted when the variable type and scope remain compatible. The runtime `only_if_unset` option no longer changes whether the editor's static registry recognizes a writer.
- Variable pickers now exclude definitions from unreachable/detached nodes, matching the executable graph and NXB export boundary.
- Keypad button IDs are generated internally, hidden from the form, and newly generated IDs are unique across the project. Existing stored IDs are preserved when editing a keypad.
- The condition and While editors let users choose a keypad button by its visible title. The graph still stores the corresponding internal button ID as the condition value.
- New and edited input-capture blocks read message text rather than replacing the response variable with the internal button ID. The built-in `button_id` variable remains available for condition checks.
- Engine source and the NXB v6 package contract were not changed. The actual incoming Rubika update mapping (message text versus auxiliary button ID) still requires a live-chat verification; a successful Android build alone does not certify that network behavior.

### Latest verification

- GitHub Actions run [49164173064](https://github.com/mohammadrezaRX/Nexora/actions/runs/49164173064) succeeded on commit `91f818632ce3026f0cf674aa76cd20ceedd4e854`.
- Android resources and Java sources compiled, the Debug APK was packaged, and the workflow uploaded artifact `NEXORA-editor-v2-debug-apk`.
- Artifact size: 1,384,536 bytes. Artifact expires December 27, 2026.
- Physical-device installation and live Rubika keyboard interaction have not yet been verified for this pass.


## Bot account, permission and ownership management (2026-12-16)

- Integrated the live Engine management API source, migrations, scripts, docs and automated tests with the current Android editor branch in `management-ownership`.
- Android Bot Management now exposes account ID add/reactivate, disable/enable and removal; direct permission grant/revoke; role assignment/removal; role permission grant/revoke; permission and role creation/removal.
- The API returns the current `owner_user_id` in bot lists and management snapshots.
- Added a confirmed ownership-transfer operation. The app asks for the recipient ID, requires the exact bot ID to be typed as confirmation, then presents a final confirmation dialog.
- The Engine validates that the expected current owner still matches, the recipient exists and is active, and the recipient remains under the 10-bot limit. Ownership is changed atomically; successful transfers are written to `bot_ownership_transfers`.
- Transfer preserves the bot's graph versions, credentials, runtime status and per-bot account/role/permission configuration. Owner-scoped bot lists automatically show the bot to the new owner and hide it from the previous owner.
- Added migration `015_bot_ownership_transfers.sql` and API coverage for successful transfers, incorrect confirmation, stale owner IDs, inactive recipients, self-transfer and quota enforcement.
- Verification/build and physical-device QA are intentionally deferred until the full management milestone is complete; no manual device test has been requested or performed in this stage.
