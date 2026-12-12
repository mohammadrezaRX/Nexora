CREATE TABLE support_tickets (
    ticket_id TEXT PRIMARY KEY,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    chat_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'waiting_operator', 'in_progress', 'resolved', 'closed')),
    operator_chat_id TEXT,
    operator_sender_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT
);

CREATE TABLE support_ticket_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL REFERENCES support_tickets(ticket_id) ON DELETE CASCADE,
    actor_type TEXT NOT NULL DEFAULT 'system'
        CHECK (actor_type IN ('system', 'user', 'operator')),
    event_type TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_support_tickets_owner_chat
    ON support_tickets(bot_id, chat_id, created_at DESC);
CREATE INDEX idx_support_tickets_status
    ON support_tickets(bot_id, status, updated_at DESC);
CREATE INDEX idx_support_ticket_events_ticket
    ON support_ticket_events(ticket_id, created_at DESC);
