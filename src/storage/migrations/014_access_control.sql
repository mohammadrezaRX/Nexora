CREATE TABLE bot_accounts (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    platform_user_id TEXT NOT NULL CHECK(length(platform_user_id) BETWEEN 1 AND 128),
    display_name TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, platform_user_id)
);
CREATE TABLE bot_permissions (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    permission_key TEXT NOT NULL CHECK(length(permission_key) BETWEEN 1 AND 128),
    title TEXT, description TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, permission_key)
);
CREATE TABLE bot_roles (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    role_key TEXT NOT NULL CHECK(length(role_key) BETWEEN 1 AND 64),
    title TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, role_key)
);
CREATE TABLE bot_role_permissions (
    bot_id TEXT NOT NULL, role_key TEXT NOT NULL, permission_key TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, role_key, permission_key),
    FOREIGN KEY (bot_id, role_key) REFERENCES bot_roles(bot_id, role_key) ON DELETE CASCADE,
    FOREIGN KEY (bot_id, permission_key) REFERENCES bot_permissions(bot_id, permission_key) ON DELETE CASCADE
);
CREATE TABLE bot_account_roles (
    bot_id TEXT NOT NULL, platform_user_id TEXT NOT NULL, role_key TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, platform_user_id, role_key),
    FOREIGN KEY (bot_id, platform_user_id) REFERENCES bot_accounts(bot_id, platform_user_id) ON DELETE CASCADE,
    FOREIGN KEY (bot_id, role_key) REFERENCES bot_roles(bot_id, role_key) ON DELETE CASCADE
);
CREATE TABLE bot_account_permissions (
    bot_id TEXT NOT NULL, platform_user_id TEXT NOT NULL, permission_key TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, platform_user_id, permission_key),
    FOREIGN KEY (bot_id, platform_user_id) REFERENCES bot_accounts(bot_id, platform_user_id) ON DELETE CASCADE,
    FOREIGN KEY (bot_id, permission_key) REFERENCES bot_permissions(bot_id, permission_key) ON DELETE CASCADE
);
CREATE TABLE bot_capabilities (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    capability_key TEXT NOT NULL CHECK(length(capability_key) BETWEEN 1 AND 64),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, capability_key)
);
CREATE INDEX idx_bot_accounts_active ON bot_accounts(bot_id, is_active, platform_user_id);
CREATE INDEX idx_bot_roles_permission ON bot_role_permissions(bot_id, permission_key, role_key);
CREATE INDEX idx_bot_account_roles_user ON bot_account_roles(bot_id, platform_user_id, role_key);
CREATE INDEX idx_bot_account_permissions_user ON bot_account_permissions(bot_id, platform_user_id, permission_key);
CREATE INDEX idx_bot_capabilities_active ON bot_capabilities(bot_id, is_active, capability_key);
