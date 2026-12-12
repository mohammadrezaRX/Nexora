CREATE TABLE IF NOT EXISTS bot_creation_sessions (
    chat_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    step TEXT NOT NULL CHECK (step IN ('awaiting_name', 'awaiting_token')),
    display_name TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_bot_creation_sessions_owner
    ON bot_creation_sessions(owner_user_id);
