# NEXORA — Variables & Type System Progress
Date: 2026-12-10

## Implemented

### Engine-side registry
- Added `src/engine/variables.py` as the Python runtime's internal variable/type schema.
- Built-in system variables are identified centrally: `message_text`, `button_id`, `chat_id`, `sender_id`, and `message_id`.
- Supported internal types include `any`, `text`, `number`, `boolean`, `file_ref`, `file_info`, and `file_list`.
- Scope contracts distinguish system, temporary, conversation, user, and bot values.
- The registry collects definitions and outputs from variable, conversation, input, file, and compatibility/runtime blocks.
- Duplicate declarations within the same scope and conflicting type/scope assignments are rejected.
- Condition references are checked for declaration and operator/type compatibility. `exists` and `not_exists` can probe a value that is not yet present.
- Known literal values for number and boolean variable declarations are checked before runtime.
- File send/inspect/exists/delete nodes establish a file-reference type contract, including persistent user- and bot-scoped references.

### Persistent-value compatibility
- Text templates may refer to conversation/user/bot values created by an earlier message or graph version. Such values are not required to be re-declared in every new graph snapshot.
- Opaque file references may be rendered in message templates; the runtime remains responsible for resolving the reference and enforcing file ownership.
- Numeric Input Capture values are now stored as numeric values (integer or finite float) instead of always being stored as strings.

### Android editor
- Added `graph/VariableRegistry.java` for the visual editor's variable catalog and matching validation contract.
- The variable picker now uses the registry rather than rebuilding its own separate list of variable-producing block types.
- Variable edit forms now expose the value type, scope, and initialize-only-if-unset behavior in addition to the name and value.
- Android graph validation invokes the variable registry and checks scope-aware duplicate declarations and literal number/boolean values.
- Creator-facing editing remains visual; the type registry is internal and does not expose JSON or code as an authoring interface.

## Branding correction
- Confirmed `D:\Rubika Bot Builder\nexora_back.png` is the full-background original brand asset.
- `nexora_icon.png` is the transparent logo-only variant and is not used for the launcher.
- Copied `nexora_back.png` unchanged to `app/src/main/res/drawable-nodpi/ic_launcher.png`.
- SHA-256 source and destination match:
  `3C3B5615585E3F67D9147E7FEF6BA1F9CA83EE93D4562671670B94BBBE918A6F`.
- Android Manifest uses `@drawable/ic_launcher` for both icon and roundIcon; MainActivity header loads the same resource.

## Backup
- Android: `D:\NEXORA\backups\variables_work_20261210_1710`
- Python engine/tests: `D:\Rubika Bot Builder\backups\variables_work_20261210_1710`
- Previous APK preserved before rebuilding in the Android backup.

## Verification
- Python runtime/unit tests: **138 passed, 0 failures**.
- Python `compileall -q src tests scripts`: passed.
- Android SDK-only build: **BUILD SUCCESS**.
- APK: `D:\NEXORA\build\NEXORA-debug.apk`.
- APK size: 1,341,270 bytes.
- APK signature verification: v1, v2, and v3 true.
- No physical-device install or visual/touch QA was performed in this step.

## Remaining work in this area
- Extend the schema to cover all dynamic outputs and every variable-consuming field with explicit compatibility rules.
- Add broader regression coverage for variable scope isolation, persisted values, file references, and imports from older NXB contracts.
- Ensure Android and Python schema contracts remain synchronized as blocks evolve.
- A full data-flow/type inference pass across branch reachability is not complete yet; the current registry is a graph-level symbol/type contract, not a static compiler with path-sensitive definite-assignment analysis.

## Next planned milestone
- Complete end-to-end Button & Event verification: keypad labels, stable Button IDs, duplicate prevention, callback delivery, and `button_id` routing.
- Continue the Android Test Lab UI and local offline bridge only after the variable and event contracts are stable.
