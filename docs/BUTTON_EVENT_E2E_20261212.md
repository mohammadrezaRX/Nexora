# Button & Event System — End-to-End Verification
Date: 2026-12-12

## Result

The Button ID software path is now covered end-to-end in an offline integration test. The existing runtime implementation already carried the ID from the visual keypad configuration to the engine context; the missing piece was a test that exercised the real ActiveBotRuntime adapter with a Rubika-shaped callback.

This is an offline software verification, not a claim that a real Rubika account or physical Android device was tested.

## Verified path

1. **Android authoring**
   - The keypad editor stores labels and stable IDs as parallel `rows` and `button_ids` arrays.
   - Each non-empty button requires an ID.
   - IDs must match the ASCII identifier shape, be at most 64 characters, and be unique within the keypad.
   - Editing a keypad restores its saved IDs instead of regenerating them.

2. **NXB package**
   - The Android graph document emits engine contract version 5.
   - The NXB compiler writes the graph package JSON without stripping per-node configuration.
   - The Engine decoder accepts contract version 5 and validates keypad ID shape, row alignment and uniqueness.
   - Added tests verify that custom IDs survive decoding and duplicated IDs are rejected.

3. **Outbound Rubika Chat Keypad**
   - `BotEngine` forwards `rows` and `button_ids` to the sender.
   - `RubikaTextSender` sends each supplied ID as the Rubika button's `id`, keeping the visible label in `button_text`.
   - Legacy graphs without explicit IDs continue to receive deterministic fallback IDs (`nx_row_column`).
   - The outgoing request uses `chat_keypad_type = New`.

4. **Incoming callback and routing**
   - The project's Rubika API contract documents Chat Keypad presses as `NewMessage` updates with `aux_data.button_id`.
   - `RubikaUpdate.from_api` preserves the message payload.
   - `ActiveBotRuntime` extracts a non-empty string from `new_message.aux_data.button_id` and passes it into `BotEngine.execute`.
   - The engine exposes the value as the built-in `button_id` variable, which can be compared in `logic.condition` or read by `input.capture` configured with `input_source = button_id`.

## Added automated coverage

- `test_sender_builds_rubika_reply_keypad_payload`: verifies custom IDs and labels in the outbound keypad payload.
- `test_sender_keeps_legacy_fallback_ids_when_ids_are_absent`: preserves old graph behavior.
- `test_button_id_round_trip_routes_active_bot_execution`: sends a keypad through ActiveBotRuntime, feeds back a Rubika-shaped `aux_data.button_id` event, and verifies that the intended condition branch executes.
- `test_contract_v5_preserves_custom_button_ids_for_callback_routing`: verifies NXB contract v5 preserves the IDs and condition reference.
- `test_contract_v5_rejects_duplicate_button_ids_in_package`: verifies invalid duplicate IDs are rejected during package validation.

## CI result

GitHub Actions run: [Engine Tests — run 48970322695](https://github.com/mohammadrezaRX/Nexora/actions/runs/48970322695)

- Python 3.12 setup: passed.
- `python -m compileall -q src tests scripts`: passed.
- `python -m unittest discover -s tests -v`: **142 tests passed, 0 failed**.
- New round-trip and NXB v5 tests passed in that run.

## Not yet verified

- A real customer bot has not been exercised with a user-owned Rubika token and a real button press.
- Physical Android touch/visual QA for the keypad editor has not been performed in this milestone.
- Inline Keypad is deliberately outside this implementation: the current local polling contract covers Chat Keypad callbacks; Inline Keypad requires the separate HTTPS `receiveInlineMessage` webhook described in `docs/RUBIKA_API.md`.

## Next step

Run a controlled live Chat Keypad test using a dedicated test bot after the owner has configured it, then proceed to the Android Test Lab chat UI and offline BotEngine adapter.
