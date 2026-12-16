CREATE TABLE IF NOT EXISTS bot_ownership_transfers (
    transfer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    previous_owner_user_id TEXT NOT NULL,
    new_owner_user_id TEXT NOT NULL,
    transferred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (previous_owner_user_id <> new_owner_user_id)
);

CREATE INDEX IF NOT EXISTS idx_bot_ownership_transfers_bot
    ON bot_ownership_transfers(bot_id, transferred_at);
