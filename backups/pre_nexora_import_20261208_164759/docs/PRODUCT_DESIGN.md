# Product Design — Current MVP

## Product promise

Create and run a Rubika bot without writing code. Owners build behavior from approved blocks; the same engine serves every UI. Arbitrary user Python, shell, eval and unrestricted database/file access are outside the product boundary.

## Current user journey

1. Open the central Bot Builder bot.
2. Create a bot draft and enter a display name.
3. On the host machine, connect the user's token through the hidden local CLI prompt. Never send the token in Rubika chat.
4. Choose the bot from «ربات‌های من».
5. Open «ساخت منطق ربات» while the bot is disabled.
6. Add blocks through the chat wizard. Each action saves the Draft.
7. Preview, validate and publish the graph.
8. Explicitly activate the bot after publication.

Publishing does not activate a bot. A published version is immutable; further edits clone it into a new Draft.

## Current product modules

- Central chat UI: onboarding, bot list, management, graph authoring and publishing.
- Bot Engine: allow-listed interpreter, validator, runtime limits and execution traces.
- Graph Repository: transactional Draft persistence and version publication.
- Conversation State: optional per-bot/per-chat scalar values with TTL.
- Rubika Adapter: API operations, polling, Chat Keypad and normalized text.
- Bot Manager: ownership, lifecycle, credential references and activation.
- Customer Runtime: independent API client and Engine per enabled bot.

Templates, public marketplace, moderation, paid plans and Web UI are future modules, not available capabilities yet.

## Block language in the current MVP

- Message trigger
- Send text
- Set temporary variable
- Set persistent conversation variable
- Delete persistent conversation variable
- Condition with text/numeric operators and true/false outputs
- Controlled delay (0–5 seconds)
- End

## Runtime semantics

- A published bot version is immutable during an execution.
- Each incoming update creates a scoped ExecutionContext.
- Temporary variables live only for one execution.
- Conversation variables are scoped by bot and chat and expire according to TTL.
- Conditions choose one outgoing branch.
- Graph V1 rejects cycles. Future loop blocks must have explicit iteration/time/resource limits.
- A failing block stops that graph execution with a controlled error; it must not crash the receiver or other bots.
- Execution traces store node/status/timing metadata, not message content or variable values.
- Limits: 500 nodes/steps, 30 seconds total execution, 10 seconds per send, 5 seconds per delay, 4096 characters per outgoing text.

## UI and keypad policy

- Current graph authoring is a chat-based wizard using persistent Chat Keypad controls.
- The current wizard can append reply blocks, equality/contains condition branches, temporary/persistent variables, memory deletion and delay; it can preview and publish.
- This is not yet a drag-and-drop visual canvas. Block insertion appends to all terminal paths; complex rearrangement/edit/remove remains future work.
- Chat Keypad is used for navigation/management in the current local polling deployment.
- Inline Keypad requires the separate receiveInlineMessage HTTPS Webhook endpoint and is not exposed as active UI.

## Future phases

- Wait for reply/resume and durable execution queue.
- User-bot keyboards, media/files and scheduled triggers.
- Bounded loops and reusable subflows.
- Template library with independent copies/versioning/moderation.
- Web panel using the same application services.
- HTTPS Webhook, monitoring, backups and server deployment.
