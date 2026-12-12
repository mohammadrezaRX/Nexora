PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    account_status TEXT NOT NULL DEFAULT 'active'
        CHECK (account_status IN ('active', 'suspended', 'deleted'))
);

CREATE TABLE IF NOT EXISTS bots (
    bot_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    display_name TEXT NOT NULL,
    platform_bot_id TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'disabled'
        CHECK (status IN ('active', 'disabled', 'expired', 'deleted')),
    active_version INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bot_versions (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    entry_node_id TEXT NOT NULL,
    version_status TEXT NOT NULL DEFAULT 'draft'
        CHECK (version_status IN ('draft', 'published', 'archived')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, version)
);

CREATE TABLE IF NOT EXISTS bot_nodes (
    bot_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    node_id TEXT NOT NULL,
    node_kind TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (bot_id, version, node_id),
    FOREIGN KEY (bot_id, version)
        REFERENCES bot_versions(bot_id, version) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bot_edges (
    bot_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    source_node_id TEXT NOT NULL,
    output_key TEXT NOT NULL,
    target_node_id TEXT NOT NULL,
    PRIMARY KEY (bot_id, version, source_node_id, output_key),
    FOREIGN KEY (bot_id, version, source_node_id)
        REFERENCES bot_nodes(bot_id, version, node_id) ON DELETE CASCADE,
    FOREIGN KEY (bot_id, version, target_node_id)
        REFERENCES bot_nodes(bot_id, version, node_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS update_offsets (
    bot_id TEXT PRIMARY KEY REFERENCES bots(bot_id) ON DELETE CASCADE,
    next_offset_id TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS processed_updates (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    update_id TEXT NOT NULL,
    processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, update_id)
);

CREATE TABLE IF NOT EXISTS executions (
    execution_id TEXT PRIMARY KEY,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    chat_id TEXT NOT NULL,
    update_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed', 'limited')),
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TEXT,
    error_code TEXT,
    FOREIGN KEY (bot_id, version) REFERENCES bot_versions(bot_id, version)
);

CREATE TABLE IF NOT EXISTS conversation_state (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    chat_id TEXT NOT NULL,
    state_key TEXT NOT NULL,
    value_json TEXT NOT NULL,
    expires_at TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, chat_id, state_key)
);

CREATE TABLE IF NOT EXISTS templates (
    template_id TEXT PRIMARY KEY,
    owner_user_id TEXT REFERENCES users(user_id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    visibility TEXT NOT NULL DEFAULT 'private'
        CHECK (visibility IN ('private', 'public', 'unlisted')),
    moderation_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (moderation_status IN ('pending', 'approved', 'rejected', 'disabled')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS template_versions (
    template_id TEXT NOT NULL REFERENCES templates(template_id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    graph_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (template_id, version)
);

CREATE INDEX IF NOT EXISTS idx_bots_owner ON bots(owner_user_id);
CREATE INDEX IF NOT EXISTS idx_bots_status ON bots(status);
CREATE INDEX IF NOT EXISTS idx_executions_bot_started ON executions(bot_id, started_at);
CREATE INDEX IF NOT EXISTS idx_conversation_expiry ON conversation_state(expires_at);
