"""
Crash Recovery and Persistence Manager (§10.2).
Detects incomplete tasks from previous sessions and handles recovery.
Manages session_summary.md generation at wave boundaries.
"""
import os
from typing import Optional

from common.db import get_db, init_schema


class PersistenceManager:
    """
    Handles crash recovery and cross-session state management.

    Recovery strategy:
      1. On startup, scan for tasks stuck in 'running' state
      2. Mark them as 'failed' with a recovery note
      3. If retry budget remains, re-queue them as 'pending'
      4. Generate session_summary.md with the recovered state
    """

    def __init__(self, agent_dir: str):
        self.agent_dir = agent_dir
        self._db = None

    @property
    def db(self):
        if self._db is None:
            self._db = get_db(self.agent_dir)
            init_schema(self._db)
        return self._db

    # ═══════════════════════════════════════════════
    # Crash Recovery
    # ═══════════════════════════════════════════════

    def recover_from_crash(self) -> dict:
        """
        Detect and recover from a previous crash.
        Tasks stuck in 'running' are either re-queued or marked failed.

        Returns dict with: recovered_count, failed_count, details.
        """
        # Find tasks stuck in 'running' (indicator of a crash)
        stuck = self.db.execute("""
            SELECT t.id, t.persona, t.wave, t.retry_count, t.max_retries,
                   t.instruction
            FROM tasks t
            WHERE t.status = 'running'
        """).fetchall()

        if not stuck:
            return {
                "recovered_count": 0,
                "failed_count": 0,
                "details": [],
                "message": "✅ No hay tareas en estado 'running'. Sin crash detectado.",
            }

        recovered = 0
        permanently_failed = 0
        details = []

        for task in stuck:
            task_id = task["id"]

            if task["retry_count"] < task["max_retries"]:
                # Re-queue: still has retry budget
                with self.db:
                    self.db.execute("""
                        UPDATE tasks
                        SET status = 'pending',
                            retry_count = retry_count + 1,
                            updated_at = datetime('now')
                        WHERE id = ?
                    """, (task_id,))

                    # Release any held locks
                    self.db.execute(
                        "DELETE FROM agent_locks WHERE locked_by = ?",
                        (task_id,),
                    )

                recovered += 1
                details.append({
                    "task_id": task_id,
                    "action": "re-queued",
                    "retries_remaining": task["max_retries"] - task["retry_count"] - 1,
                })
            else:
                # Permanently failed: no retries left
                with self.db:
                    self.db.execute("""
                        UPDATE tasks
                        SET status = 'failed',
                            updated_at = datetime('now')
                        WHERE id = ?
                    """, (task_id,))

                    self.db.execute("""
                        INSERT OR REPLACE INTO task_results
                            (task_id, status, summary, error_detail)
                        VALUES (?, 'failed', ?, ?)
                    """, (
                        task_id,
                        f"Crash recovery: tarea sin reintentos disponibles",
                        f"Tarea '{task_id}' estaba en 'running' al iniciar. "
                        f"Reintentos agotados ({task['max_retries']}).",
                    ))

                    self.db.execute(
                        "DELETE FROM agent_locks WHERE locked_by = ?",
                        (task_id,),
                    )

                permanently_failed += 1
                details.append({
                    "task_id": task_id,
                    "action": "failed_permanently",
                    "reason": "max retries exceeded",
                })

        return {
            "recovered_count": recovered,
            "failed_count": permanently_failed,
            "details": details,
            "message": (
                f"🔄 Crash recovery: {recovered} re-encoladas, "
                f"{permanently_failed} marcadas como fallidas permanentemente."
            ),
        }

    # ═══════════════════════════════════════════════
    # Session Summary
    # ═══════════════════════════════════════════════

    def generate_session_summary(self, wave: Optional[int] = None) -> str:
        """
        Generate session_summary.md at the START of a wave.
        This ensures the next chat session has a consistent checkpoint.

        Returns the summary content.
        """
        # Get overall status
        rows = self.db.execute("""
            SELECT status, COUNT(*) as cnt FROM tasks GROUP BY status
        """).fetchall()
        status_counts = {r["status"]: r["cnt"] for r in rows}
        total = sum(status_counts.values())

        # Get wave details
        wave_rows = self.db.execute("""
            SELECT wave, COUNT(*) as total,
                   SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) as done,
                   SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) as failed
            FROM tasks GROUP BY wave ORDER BY wave
        """).fetchall()

        # Build summary
        lines = [
            f"# Session Summary",
            f"",
            f"## Estado General",
            f"- Total: {total} tareas",
            f"- Completadas: {status_counts.get('completed', 0)}",
            f"- Fallidas: {status_counts.get('failed', 0)}",
            f"- Pendientes: {status_counts.get('pending', 0)}",
            f"- En ejecución: {status_counts.get('running', 0)}",
            f"",
            f"## Oleadas",
        ]

        for wr in wave_rows:
            icon = "✅" if wr["done"] == wr["total"] else "🔄" if wr["failed"] == 0 else "⚠️"
            lines.append(
                f"- {icon} Oleada {wr['wave']}: {wr['done']}/{wr['total']} "
                f"({wr['failed']} fallidas)"
            )

        # Get recent results (last 5)
        results = self.db.execute("""
            SELECT tr.task_id, tr.status, tr.summary
            FROM task_results tr
            ORDER BY tr.completed_at DESC
            LIMIT 5
        """).fetchall()

        if results:
            lines.extend(["", "## Últimos Resultados"])
            for r in results:
                icon = "✅" if r["status"] == "completed" else "❌"
                lines.append(f"- {icon} {r['task_id']}: {r['summary'] or 'N/A'}")

        content = "\n".join(lines) + "\n"

        # Write to disk
        summary_path = os.path.join(self.agent_dir, "memory", "session_summary.md")
        os.makedirs(os.path.dirname(summary_path), exist_ok=True)
        with open(summary_path, "w", encoding="utf-8") as f:
            f.write(content)

        return content

    # ═══════════════════════════════════════════════
    # Stale Lock Cleanup
    # ═══════════════════════════════════════════════

    def cleanup_stale_locks(self) -> int:
        """
        Remove locks held by tasks that are no longer running.
        Returns count of cleaned locks.
        """
        with self.db:
            cursor = self.db.execute("""
                DELETE FROM agent_locks
                WHERE locked_by NOT IN (
                    SELECT id FROM tasks WHERE status = 'running'
                )
            """)
        return cursor.rowcount

    # ═══════════════════════════════════════════════
    # Full Startup Sequence
    # ═══════════════════════════════════════════════

    def startup(self, wave: Optional[int] = None) -> dict:
        """
        Run the complete startup sequence:
          1. Crash recovery
          2. Stale lock cleanup
          3. Session summary generation

        Call this at the start of each new chat session.
        """
        recovery = self.recover_from_crash()
        locks_cleaned = self.cleanup_stale_locks()
        summary = self.generate_session_summary(wave)

        return {
            "recovery": recovery,
            "locks_cleaned": locks_cleaned,
            "summary_generated": True,
            "message": (
                f"{recovery['message']} "
                f"Locks limpiados: {locks_cleaned}. "
                f"Summary actualizado."
            ),
        }
