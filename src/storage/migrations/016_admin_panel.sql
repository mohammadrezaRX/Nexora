-- Durable, bot-scoped hidden admin sessions and two-party owner transfers.
CREATE TABLE bot_admin_sessions (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    chat_id TEXT NOT NULL,
    owner_user_id TEXT NOT NULL,
    step TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, chat_id)
);
CREATE INDEX idx_bot_admin_sessions_expiry ON bot_admin_sessions(expires_at);
CREATE INDEX idx_bot_admin_sessions_owner ON bot_admin_sessions(bot_id, owner_user_id);

CREATE TABLE bot_owner_transfer_requests (
    request_id TEXT PRIMARY KEY,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    requester_user_id TEXT NOT NULL,
    target_user_id TEXT NOT NULL,
    token_hash BLOB NOT NULL CHECK(length(token_hash) = 32),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK(status IN ('pending', 'accepted', 'cancelled', 'expired')),
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    accepted_at TEXT
);
CREATE INDEX idx_owner_transfer_pending
    ON bot_owner_transfer_requests(bot_id, target_user_id, status, expires_at);
