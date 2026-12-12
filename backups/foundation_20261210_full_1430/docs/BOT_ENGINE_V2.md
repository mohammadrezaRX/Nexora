# Bot Engine V2 — Execution, Graph Builder and State

## Design boundaries

The user interface creates graph data; it does not execute user-authored code. The engine is an allow-listed interpreter. Each graph version is immutable after publication. The runtime reads the active published version for each new update and creates an independent execution context.

## Graph lifecycle

1. A bot starts with a draft version containing message trigger and end nodes.
2. The owner disables the bot before editing.
3. SQLiteGraphRepository.ensure_draft returns the current draft or clones the active published version into a new draft.
4. Every edit writes the graph nodes and edges transactionally.
5. The validator checks block types/configuration, required outputs, edge targets, reachability and acyclic structure.
6. Publishing validates again, archives the preceding published version and updates bots.active_version atomically.
7. Publishing does not activate the bot. Activation is an explicit management action and requires a credential.

## Block contracts

| Kind | Configuration | Outputs | Semantics |
|---|---|---|---|
| trigger.message | none | next | Starts on a new text message |
| message.send_text | text | next | Interpolates variables and sends normalized non-empty text |
| data.set_variable | name, value | next | Sets a variable for this execution only |
| data.set_conversation | key, value, ttl_seconds | next | Persists a scalar for this bot/chat with TTL |
| data.delete_conversation | key | next | Deletes a persisted value for this bot/chat |
| logic.condition | variable, operator, value | true, false | Selects one branch |
| flow.delay | seconds | next | Sleeps for 0–5 seconds |
| flow.end | none | none | Terminates the current path |

## Condition operators

Text: eq, ne, contains, not_contains, starts_with, ends_with, is_empty, not_empty.

Numeric: gt, gte, lt, lte. Numeric comparisons use Decimal and reject nonnumeric or non-finite values.

## Variables and memory

Built-ins: message_text, chat_id, sender_id, message_id.

- Temporary variables exist only inside the current ExecutionContext.
- Conversation variables are stored under bot ID + chat ID + key.
- Values are scalar JSON values. Keys must be valid identifiers, at most 64 characters, and cannot shadow built-ins.
- TTL is between 1 second and 30 days. The current chat wizard uses 7 days.
- State is not copied into execution traces. It is not a transcript or message archive.

## Runtime protection

- Maximum 500 nodes per graph and 500 executed steps.
- Maximum 30 seconds per execution.
- Maximum 10 seconds per send operation.
- Maximum 5 seconds per delay block.
- Maximum 4096 characters per outgoing text.
- Invalid graphs return INVALID_GRAPH; block errors use sanitized error codes.
- Empty messages after variable interpolation are rejected.
- Cancellation is re-raised after recording EXECUTION_CANCELLED.
- Malformed graph JSON is contained at the customer runtime boundary.
- Python, shell, eval, arbitrary import, unrestricted SQL and arbitrary file access are not supported.

## Observability

executions stores execution metadata and execution_steps stores node ID/type, step status, duration and sanitized error code. Raw user text and variable values are not copied into these tables.

## Current UI authoring mode

The current Graph Builder is a chat-based wizard using Rubika Chat Keypad. It supports add-reply, exact-equality or contains condition (two reply branches), temporary variable, persistent conversation variable, delete memory key, delay, preview and publish. It is not yet a drag-and-drop visual editor. Inline Keypad and per-message controls wait for an HTTPS Webhook.

## Not yet implemented

Wait/resume, user-bot keypads, media and files, scheduled triggers, bounded loops, reusable subflows, persistent queue/recovery, template marketplace, web visual editor and HTTPS Webhook delivery.
