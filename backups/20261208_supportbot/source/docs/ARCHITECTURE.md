# NEXORA Architecture — Initial Contract

## Responsibility split

1. Android Editor owns touch interaction, graph editing, local draft serialization and package export.
2. Graph Model stores node IDs, allow-listed block kinds, JSON configuration and directed output edges.
3. Validator checks graph shape and known engine block contracts before compilation.
4. NXB Compiler emits the versioned binary package.
5. Engine Importer verifies the package header, payload size, SHA-256 digest, schema and engine contract; it then converts the graph into the engine's immutable BotDefinition.
6. Existing Rubika Bot Builder remains the only runtime, token vault, polling coordinator and message sender.

## Existing engine contract

The first NEXORA contract is engineContractVersion = 2, matching the block registry and graph repository currently in D:\Rubika Bot Builder.

Supported kinds:
- trigger.message — output next
- message.send_text — config text, output next
- data.set_variable — config name and value, output next
- data.set_conversation — config key, value and ttl_seconds, output next
- data.delete_conversation — config key, output next
- logic.condition — config variable, operator and value; outputs true and false
- flow.delay — config seconds, output next
- flow.end — no outputs

The importer delegates final structural and configuration validation to src.engine.validation.validate_definition. It does not duplicate the runtime's authority.

## NXB1 binary format

All integer fields are big-endian:

- 4-byte magic: NXB1
- unsigned 16-bit package schema version: 1
- unsigned 32-bit UTF-8 JSON payload length
- 32-byte SHA-256 digest of the payload
- UTF-8 JSON payload

The JSON contains format, schemaVersion, engineContractVersion, entryNodeId, nodes, edges, and optional editor-only layout. The importer ignores editor-only layout data.

## Import lifecycle

- Package is validated before any database mutation.
- Bot ID and owner ID are supplied to the local importer, not trusted from the package.
- ensure_draft enforces owner isolation and refuses active bots.
- save_draft writes through the existing SQLite graph repository.
- Import never publishes or activates the bot.
- The existing central bot workflow remains responsible for explicit preview/publish/activation.

## Transport

The first slice uses explicit .nxb file export and local host-side import. This avoids exposing the engine database or token vault to the Android application. A paired LAN bridge can be added later if required; it must authenticate, scope bot ownership, and call the same importer rather than write SQLite directly.
