-- Private owner trigger credentials. The owner ID remains bots.owner_user_id.
CREATE TABLE bot_admin_credentials (
    bot_id TEXT PRIMARY KEY REFERENCES bots(bot_id) ON DELETE CASCADE,
    code_salt BLOB NOT NULL CHECK(length(code_salt) = 16),
    code_hash BLOB NOT NULL CHECK(length(code_hash) = 32),
    hash_n INTEGER NOT NULL,
    hash_r INTEGER NOT NULL,
    hash_p INTEGER NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    failed_attempts INTEGER NOT NULL DEFAULT 0 CHECK(failed_attempts >= 0),
    locked_until TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE bot_management_sessions_new (
    chat_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    step TEXT NOT NULL CHECK (step IN ('menu', 'awaiting_name', 'confirm_delete', 'awaiting_nxb', 'awaiting_admin_code')),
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
