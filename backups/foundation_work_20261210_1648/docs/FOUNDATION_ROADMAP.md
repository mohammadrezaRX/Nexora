# NEXORA Foundation Roadmap

## Product rule

NEXORA is a general-purpose visual programming environment for bot creators. Ready-made support flows are examples and convenience templates, not the underlying product model. A creator should be able to reproduce support, sales, booking, membership, moderation, and other workflows from reusable primitives.

## Existing foundations confirmed in source

- `data.set_variable` provides execution-local variables.
- `data.set_conversation` and `data.delete_conversation` provide per-bot/per-chat persistent values.
- `input.capture` can write user input into a named variable and branch on captured/waiting/invalid.
- `logic.condition` supports string, empty, and numeric operators; its right-hand value is rendered as a variable template.
- Ticket lookup exposes `ticket_status`, `ticket_id`, timestamps, and history as ordinary runtime variables. These can be tested using general conditions rather than adding a condition for each ticket status.
- The support-specific nodes remain as optional compatibility/template conveniences for existing projects.

## Foundation slice implemented

- Persistent conversation and input-capture TTL now accept `-1` as the explicit never-expire value. The runtime translates this sentinel to the storage layer's `None` expiry; finite TTLs retain their existing limits.
- The Android editor exposes finite retention presets plus “بدون انقضا” in create and edit forms.
- Variable-template insertion is available in condition comparison values and other variable-aware text fields. Typing `{` opens the variable picker; selecting a variable inserts `{{variable_name}}`.
- The editor bundles Vazirmatn Regular under its OFL license, uses it across editor text controls with a condensed system fallback, and applies themed spinner rows, neon surfaces, and eased dialog/button feedback.
- Engine regression tests cover permanent state, variable-to-variable condition comparison, and validation.

## Next foundational work

### 1. Generic record storage

**First implementation slice completed (Dec 9, 2026):** data.record is now an allow-listed executable node in the NEXORA editor and Rubika Bot Builder runtime. SQLite persistence supports upsert, get, update, delete, and list. Collection and field names are creator-defined; field values support runtime variable templates; read mappings expose stored fields as ordinary variables. Records are isolated by (bot_id, chat_id, collection, record_id). The engine enforces 32 fields, a 16 KB JSON payload, identifier validation, and bounded list size. The NXB engine contract is version 5 and the importer accepts contract 5 while retaining versions 2-4.

Remaining work: add richer typed/nested field values, configurable record expiry/retention, query/filter/sort pagination, and optional cross-chat owner-scoped collections with explicit authorization. Dedicated support-ticket blocks remain for compatibility until generic workflows fully replace their behavior.

### 2. Expression engine

Move from a single comparison and flat AND/OR group to a safe expression tree:
- literal or variable operands on both sides;
- typed string, numeric, boolean, and existence checks;
- nested AND/OR/NOT groups;
- predictable null/missing-value behavior;
- bounded expression depth and node count.

Ticket status checks then become ordinary expressions such as `ticket_status == desired_status`, where both names are creator-defined variables.

### 3. Creator-defined bot settings

Add a project-level settings schema with setting key, type, label, default, required flag, and validation constraints. Export it with the package and expose values to runtime templates as variables. The runtime/manager should let the bot owner configure values without editing the graph. Secrets must use the existing credential vault, never package plaintext.

### 4. Reusable building blocks

Add reusable subflows/actions only after the record, variable, and expression contracts stabilize. Avoid creating a separate block for every business scenario.

### 5. Design system completion

Replace remaining platform-default list/dialog presentations with NEXORA-styled components. Standardize spacing, control heights, typography, focus/pressed states, reduced-motion behavior, and animations across compact and large screens.

## Compatibility and safety constraints

- Existing NXB contract versions and support templates must continue to import.
- New package contracts must be versioned and validated by both editor and engine.
- Never allow arbitrary Python, shell, JavaScript, or executable code inside user packages.
- Generic records must be isolated by bot and chat/owner; no cross-customer reads.
- Never-expiring data must be visible to creators and explicitly deletable.
- No live bot should be activated automatically by importing or editing a package.
