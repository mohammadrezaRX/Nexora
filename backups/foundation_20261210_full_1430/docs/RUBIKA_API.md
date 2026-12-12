# Rubika Bot API Contract

Source checked: official Rubika Bot API documentation, 2026-12-07.

## Transport
- Base request URL: `https://botapi.rubika.ir/v3/{token}/{method}`.
- Requests use HTTP POST.
- `getMe` returns the bot identity and is the first safe connectivity check.
- `getUpdates` accepts `offset_id` and `limit`; persist the returned `next_offset_id` only after updates have been safely accepted.
- The official overview shows a 5-second polling example. The current local adaptive interval is a development choice, not a confirmed rate-limit recommendation.

## Chat Keypad and Inline Keypad
Rubika has two different interaction surfaces:

| Type | Where it appears | Event delivery |
|---|---|---|
| Chat Keypad | Persistent keyboard at the bottom of the chat | `NewMessage` / `Update`, with the pressed identifier in `aux_data.button_id`; compatible with the current `getUpdates` receiver |
| Inline Keypad | Glass buttons attached directly below a specific message | Separate `InlineMessage` payload through `receiveInlineMessage` Webhook |

- Chat Keypad is used for navigation and every state-changing action in the current local version.
- Inline Keypad is the preferred future surface for message-specific actions, such as selecting a branch on a particular block card or confirming an operation under the relevant message.
- Inline Keypad clicks must not be exposed as active controls in local polling mode: the official contract sends them to the separate `receiveInlineMessage` endpoint.
- Webhook mode requires a public HTTPS endpoint and a separate endpoint registration for `ReceiveInlineMessage`. The current local-only deployment has no such endpoint, so interactive glass buttons are deferred rather than shown without a working handler.
- Once HTTPS hosting exists, add the webhook receiver and normalize its payload into the same internal interaction contract used by Chat Keypad.

## Implementation choices
- Use local polling for the current development phase.
- Treat offset IDs as opaque strings.
- Keep one independent polling offset per bot token.
- The current coordinator has adaptive polling, but the effective interval and API rate-limit behavior still need controlled live verification.
- API errors must be sanitized so request URLs and tokens never enter logs.
- The UI chooses Chat Keypad for all live interactions until the Inline Webhook receiver is deployed.

## Official references
- https://rubika.ir/botapi
- https://rubika.ir/botapi/methods
- https://rubika.ir/botapi/models
