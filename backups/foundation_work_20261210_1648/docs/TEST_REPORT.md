# Test Report

Date: 2026-12-07

## Automated tests

| Area | Passed |
|---|---:|
| Bot connection and credential handling | 6 |
| Active bot runtime | 3 |
| Central controller and bot management | 13 |
| Graph Builder chat flows | 4 |
| Conversation state and Engine integration | 6 |
| SQLite schema and foreign keys | 2 |
| Bot Engine runtime | 12 |
| Graph repository and version lifecycle | 5 |
| Graph validation | 7 |
| Polling and dynamic registration | 6 |
| Rubika API and secret handling | 6 |
| **Total** | **70** |

Result: **70 passed, 0 failed**.

## Graph Builder and repository coverage

- Add a reply and publish the draft from the simulated central chat.
- Create a condition with true/false reply branches.
- Create a contains condition.
- Add a persistent-memory deletion block.
- Save and validate appended blocks in the repository.
- Append actions after both condition branches.
- Publish a valid draft, clone the published version to a new draft and preserve the previous active version.
- Prevent a different owner from reading or publishing a graph.
- Reject an invalid graph at publish time without changing active_version.

## Conversation memory and runtime coverage

- Persist state by bot ID and chat ID; other chats/bots cannot read it.
- Delete one key without affecting other keys.
- Reject invalid keys, TTL values, and non-finite numeric values.
- Verify that conversation values survive across executions and remain isolated by chat.
- Reject a message that becomes empty after placeholder interpolation.
- Preserve LF line breaks while normalizing CRLF/CR and Unicode.
- Record cancellation as EXECUTION_CANCELLED before propagating cancellation.
- Verify safe invalid-graph result and existing execution limits.

## Management, API and polling

- Owner-scoped management, name edits, confirmation for deletion, status changes.
- DPAPI round-trip on the Windows development machine.
- Secret-safe API failures and token-file validation.
- Dynamic bot registration/unregistration and per-bot update ordering.
- Execution metadata is written without raw message text or variable values.

## Verification limits

- compileall -q src scripts tests: passed.
- The 70 tests use local SQLite and fake API clients; they are not a live customer-bot acceptance test.
- Central-bot live getMe was verified previously.
- Migration 007 was applied after creating data/botbuilder.before_graph_builder_20261207.sqlite3; both backup and migrated database passed integrity checks, and existing bot/credential-reference counts and bot status were preserved.
- The central polling process was restarted with the latest source and exactly one process chain was verified.
- Manual visual acceptance of the latest Graph Builder keypad/messages is still required.
- A user-owned bot has not yet been activated and tested end-to-end with a real message.
