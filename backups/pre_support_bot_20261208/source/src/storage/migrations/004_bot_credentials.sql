ALTER TABLE bots ADD COLUMN credential_id TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS idx_bots_credential_id
    ON bots(credential_id) WHERE credential_id IS NOT NULL;
