CREATE TABLE nxb_imports (
    import_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bot_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    owner_user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    package_sha256 TEXT NOT NULL CHECK (length(package_sha256) = 64),
    package_size INTEGER NOT NULL CHECK (package_size > 0),
    node_count INTEGER NOT NULL CHECK (node_count > 0),
    edge_count INTEGER NOT NULL CHECK (edge_count >= 0),
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TEXT,
    FOREIGN KEY (bot_id, version)
        REFERENCES bot_versions(bot_id, version) ON DELETE CASCADE
);

CREATE INDEX idx_nxb_imports_pending
    ON nxb_imports(bot_id, version, imported_at DESC);
