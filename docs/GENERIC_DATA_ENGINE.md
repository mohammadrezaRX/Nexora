# Generic Data Engine ? First Slice

## Purpose

One reusable record block is intended for tickets, orders, products, memberships, bookings, and other creator-defined entities. Scenario-specific support nodes remain backward-compatible helpers, not the storage foundation.

## Runtime block: data.record

- operation: upsert, get, update, delete, or list.
- collection: creator-defined ASCII identifier, up to 64 characters.
- record_id: rendered ID, up to 128 characters; unused for list.
- fields: JSON object with up to 32 scalar fields. String values support {{variable}} substitution.
- field_variables: mapping from stored field names to runtime variable names when reading.
- result_variable: optional variable receiving the returned record or list.

Outputs: success means a write succeeded, a record was found, or a non-empty list was returned. not_found means a requested record did not exist or the list was empty.

Upsert replaces data for the same key. Update merges fields into an existing record and does not create one. Delete removes only the exact scoped record. List currently returns at most 50 most recently updated records.

## Isolation and limits

The primary key is (bot_id, chat_id, collection, record_id). A bot cannot read another bot's records, and a chat cannot read another chat's records. SQLite foreign-key cascade removes a bot's records when the bot is deleted.

- Collection and field names must be ASCII identifiers.
- Maximum 32 fields per record; maximum encoded record size 16 KB.
- Maximum record ID 128 characters.
- List size is capped at 100 internally; the current block uses the default 50.
- Only JSON-compatible scalar values are accepted in this first slice.

## Example: upsert

    {
      "operation": "upsert",
      "collection": "tickets",
      "record_id": "{{ticket_id}}",
      "fields": {"status": "{{ticket_status}}", "subject": "{{ticket_subject}}"},
      "field_variables": {},
      "result_variable": "saved_ticket"
    }

## Example: read and map fields

    {
      "operation": "get",
      "collection": "tickets",
      "record_id": "{{ticket_id}}",
      "fields": {},
      "field_variables": {"status": "ticket_status", "subject": "ticket_subject"},
      "result_variable": "loaded_ticket"
    }

The ticket_status variable can then be checked with the existing generic condition block. No ticket-specific condition is required.

## Next increments

1. Configurable expiry/retention and creator-visible deletion tools.
2. Typed/nested field schema definitions and validation.
3. Filter, sort, pagination, and safe list iteration.
4. Explicit owner-scoped vs chat-scoped access modes and permission rules.
5. Convert the support template to generic records only after feature parity and migration tests.
