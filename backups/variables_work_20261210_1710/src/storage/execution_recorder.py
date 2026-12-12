"""SQLite persistence for Bot Engine execution lifecycle and trace metadata."""

from __future__ import annotations

from pathlib import Path

from src.engine.models import ExecutionStep
from src.storage.database import transaction


class SQLiteExecutionRecorder:
    """Stores execution metadata only; message bodies and variable values are excluded."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

    def start_execution(
        self,
        execution_id: str,
        bot_id: str,
        version: int,
        chat_id: str,
        update_id: str | None,
    ) -> None:
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO executions
                   (execution_id, bot_id, version, chat_id, update_id, status)
                   VALUES (?, ?, ?, ?, ?, 'running')""",
                (execution_id, bot_id, version, chat_id, update_id),
            )

    def finish_execution(
        self,
        execution_id: str,
        status: str,
        error_code: str | None,
        steps: tuple[ExecutionStep, ...],
    ) -> None:
        if status not in {"succeeded", "failed", "limited"}:
            raise ValueError("Invalid execution status.")

        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """UPDATE executions
                   SET status=?, finished_at=CURRENT_TIMESTAMP, error_code=?
                   WHERE execution_id=? AND status='running'""",
                (status, error_code, execution_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Execution record is missing or already finalized.")

            connection.executemany(
                """INSERT INTO execution_steps
                   (execution_id, step_index, node_id, node_kind, step_status,
                    duration_ms, error_code)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    (
                        execution_id,
                        step.step_index,
                        step.node_id,
                        step.node_kind,
                        step.status,
                        step.duration_ms,
                        step.error_code,
                    )
                    for step in steps
                ),
            )
