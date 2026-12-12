CREATE TABLE bot_files (
    file_id TEXT PRIMARY KEY,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    scope_type TEXT NOT NULL CHECK(scope_type IN ('bot','chat','user')),
    scope_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    byte_size INTEGER NOT NULL CHECK(byte_size > 0 AND byte_size <= 3145728),
    sha256 TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_bot_files_scope
    ON bot_files(bot_id,scope_type,scope_id,created_at DESC);
