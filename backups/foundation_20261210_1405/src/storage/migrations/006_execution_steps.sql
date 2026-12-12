CREATE TABLE IF NOT EXISTS execution_steps (
    execution_id TEXT NOT NULL REFERENCES executions(execution_id) ON DELETE CASCADE,
    step_index INTEGER NOT NULL CHECK (step_index >= 1),
    node_id TEXT NOT NULL,
    node_kind TEXT NOT NULL,
    step_status TEXT NOT NULL
        CHECK (step_status IN ('succeeded', 'failed', 'limited')),
    duration_ms REAL NOT NULL CHECK (duration_ms >= 0),
    error_code TEXT,
    PRIMARY KEY (execution_id, step_index)
);

CREATE INDEX IF NOT EXISTS idx_execution_steps_node
    ON execution_steps(node_kind, step_status);
