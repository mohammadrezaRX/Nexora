CREATE TABLE IF NOT EXISTS bot_management_sessions (
    chat_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    step TEXT NOT NULL CHECK (step IN ('menu', 'awaiting_name', 'confirm_delete')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_bot_management_sessions_owner
    ON bot_management_sessions(owner_user_id);
