CREATE TABLE bot_management_sessions_new (
    chat_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    step TEXT NOT NULL CHECK (step IN ('menu', 'awaiting_name', 'confirm_delete', 'awaiting_nxb')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO bot_management_sessions_new
    (chat_id, owner_user_id, bot_id, step, created_at, updated_at)
SELECT chat_id, owner_user_id, bot_id, step, created_at, updated_at
FROM bot_management_sessions;

DROP TABLE bot_management_sessions;
ALTER TABLE bot_management_sessions_new RENAME TO bot_management_sessions;

CREATE INDEX IF NOT EXISTS idx_bot_management_sessions_owner
    ON bot_management_sessions(owner_user_id);
