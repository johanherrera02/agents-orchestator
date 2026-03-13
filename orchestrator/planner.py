"""
Stateless Planner (§1.3, §7).
Decomposes issues into a Task Board, groups tasks into waves by model tier,
and orchestrates execution without accumulating state in its context.

KEY PRINCIPLE: The Planner NEVER accumulates Worker results in its active
context. Between waves, it discards everything and reconstructs its view
from agent.db (~700 tokens fixed per wave).
"""
import json
import os
from typing import Optional

from common.db import get_db, init_schema, insert_task, get_wave_status
from common.embedding_utils import retrieve_context, store_context
from common.token_estimator import estimate_mission_cost, format_budget_report
from orchestrator.dag_validator import validate_dag, get_execution_order
from orchestrator.model_router import (
    score_to_model_hint,
    estimate_complexity,
    format_wave_checkpoint,
    group_tasks_by_model,
)


class Planner:
    """
    Stateless Planner — orchestrates multi-wave task execution.

    Reconstructs context from agent.db at the start of each wave.
    Never inherits context from the previous wave directly.
    """

    def __init__(self, project_root: str = ".", agent_dir: Optional[str] = None):
        self.project_root = os.path.abspath(project_root)
        self.agent_dir = agent_dir or os.path.join(self.project_root, ".agent")
        self._db = None

    @property
    def db(self):
        """Lazy database connection."""
        if self._db is None:
            self._db = get_db(self.agent_dir)
            init_schema(self._db)
        return self._db

    # ═══════════════════════════════════════════════════
    # Context Reconstruction (stateless between waves)
    # ═══════════════════════════════════════════════════

    def build_context(self, current_wave: int, next_wave_description: str = "") -> str:
        """
        Reconstruct Planner context from agent.db.
        Called at the START of each wave — never accumulates state.

        Returns ~700 tokens of compact context:
          1. Task Board status (~100 tokens)
          2. Previous wave summaries (~200 tokens)
          3. Semantically relevant context (~400 tokens)
        """
        # 1. Task Board status for current wave
        tasks = self.db.execute("""
            SELECT t.id, t.persona, t.status, t.complexity_score,
                   tr.summary
            FROM tasks t
            LEFT JOIN task_results tr ON tr.task_id = t.id
            WHERE t.wave = ?
        """, (current_wave,)).fetchall()

        task_lines = []
        for r in tasks:
            status_icon = {"completed": "✅", "failed": "❌", "running": "🔄", "pending": "⏳"}.get(
                r["status"], "?"
            )
            summary = r["summary"] or "pending"
            task_lines.append(
                f"- {status_icon} {r['id']} ({r['persona']}, score={r['complexity_score']}): {summary}"
            )
        task_summary = "\n".join(task_lines) if task_lines else "No tasks in this wave."

        # 2. Semantically relevant context from history
        semantic_chunks = retrieve_context(self.db, query=next_wave_description, top_k=4)
        semantic_context = "\n---\n".join(
            c["content"] for c in semantic_chunks
        ) if semantic_chunks else "No relevant context found."

        return (
            f"## Estado oleada {current_wave}\n{task_summary}\n\n"
            f"## Contexto relevante\n{semantic_context}"
        )

    # ═══════════════════════════════════════════════════
    # Mission Planning
    # ═══════════════════════════════════════════════════

    def plan_mission(self, task_definitions: list[dict]) -> dict:
        """
        Build the Task Board from a list of task definitions.
        Each task definition should have:
          - id: unique task ID
          - persona: "coder" | "tester" | "reviewer" | "documenter"
          - instruction: what to do
          - wave: execution wave number (1-based)
          - files: list of relevant file paths (optional)
          - depends_on: list of task IDs (optional)
          - complexity_score: 0-10 (optional, auto-estimated if missing)

        Returns dict with: mission_id, task_count, budget, dag_valid, waves.
        """
        # Insert tasks into agent.db
        for task_def in task_definitions:
            # Auto-estimate complexity if not provided
            if "complexity_score" not in task_def or task_def["complexity_score"] == 0:
                task_def["complexity_score"] = estimate_complexity(
                    instruction=task_def["instruction"],
                    files=task_def.get("files"),
                    depends_on=task_def.get("depends_on"),
                    persona=task_def.get("persona", "coder"),
                )

            # Derive model_hint from complexity_score
            model_hint = task_def.get("model_hint") or score_to_model_hint(
                task_def["complexity_score"]
            )

            insert_task(
                self.db,
                task_id=task_def["id"],
                persona=task_def["persona"],
                instruction=task_def["instruction"],
                wave=task_def["wave"],
                files=task_def.get("files"),
                model_hint=model_hint,
                complexity_score=task_def["complexity_score"],
                depends_on=task_def.get("depends_on"),
                max_retries=task_def.get("max_retries", 3),
                timeout_seconds=task_def.get("timeout_seconds", 300),
            )

        # Validate DAG — abort if cycles detected
        is_valid, message = validate_dag(self.db)
        if not is_valid:
            return {
                "status": "error",
                "message": message,
                "task_count": len(task_definitions),
            }

        # Calculate budget
        budget = estimate_mission_cost(task_definitions)

        # Get wave summary
        waves = self._get_wave_summary()

        # Store mission context for future retrieval
        mission_summary = (
            f"Mission planned: {len(task_definitions)} tasks across {len(waves)} waves. "
            f"Estimated cost: ${budget['total_cost_usd']:.4f} USD."
        )
        store_context(self.db, mission_summary, source="mission_history")

        return {
            "status": "planned",
            "task_count": len(task_definitions),
            "budget": budget,
            "budget_report": format_budget_report(budget),
            "dag_valid": True,
            "waves": waves,
        }

    def _get_wave_summary(self) -> list[dict]:
        """Get summary of all waves with their tasks and model hints."""
        rows = self.db.execute("""
            SELECT DISTINCT wave FROM tasks ORDER BY wave
        """).fetchall()

        waves = []
        for row in rows:
            wave_num = row["wave"]
            tasks = self.db.execute(
                "SELECT id, persona, model_hint, complexity_score, instruction FROM tasks WHERE wave = ?",
                (wave_num,),
            ).fetchall()

            # Determine wave model (most common hint, biased toward heavier)
            hints = [t["model_hint"] or "medium" for t in tasks]
            wave_model = max(set(hints), key=lambda h: {"high": 3, "medium": 2, "low": 1}.get(h, 0))

            waves.append({
                "wave": wave_num,
                "model_hint": wave_model,
                "task_count": len(tasks),
                "tasks": [dict(t) for t in tasks],
            })

        return waves

    # ═══════════════════════════════════════════════════
    # Wave Execution Coordination
    # ═══════════════════════════════════════════════════

    def get_next_wave(self) -> Optional[dict]:
        """
        Determine the next wave to execute.
        Returns wave info dict, or None if all waves are complete.
        """
        rows = self.db.execute("""
            SELECT wave, COUNT(*) as total,
                   SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as done,
                   SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed
            FROM tasks
            GROUP BY wave
            ORDER BY wave
        """).fetchall()

        for row in rows:
            if row["done"] + row["failed"] < row["total"]:
                # This wave has pending/running tasks
                tasks = self.db.execute(
                    "SELECT * FROM tasks WHERE wave = ? AND status IN ('pending', 'running')",
                    (row["wave"],)
                ).fetchall()

                hints = [t["model_hint"] or "medium" for t in tasks]
                wave_model = max(set(hints), key=lambda h: {"high": 3, "medium": 2, "low": 1}.get(h, 0))

                return {
                    "wave": row["wave"],
                    "model_hint": wave_model,
                    "remaining": row["total"] - row["done"] - row["failed"],
                    "checkpoint": format_wave_checkpoint(
                        row["wave"], wave_model, [dict(t) for t in tasks]
                    ),
                }

        return None  # All waves complete

    def update_session_summary(self, wave: int) -> str:
        """
        Generate/update session_summary.md at the START of each wave.
        This ensures crash recovery has a consolidated checkpoint.
        """
        context = self.build_context(wave, "mission progress summary")

        summary_path = os.path.join(self.agent_dir, "memory", "session_summary.md")
        os.makedirs(os.path.dirname(summary_path), exist_ok=True)

        with open(summary_path, "w", encoding="utf-8") as f:
            f.write(f"# Session Summary — Wave {wave}\n\n")
            f.write(f"Generated at start of wave {wave}.\n\n")
            f.write(context)

        return context

    def get_mission_status(self) -> dict:
        """Get overall mission status."""
        rows = self.db.execute("""
            SELECT status, COUNT(*) as cnt FROM tasks GROUP BY status
        """).fetchall()

        status = {r["status"]: r["cnt"] for r in rows}
        total = sum(status.values())
        completed = status.get("completed", 0)
        failed = status.get("failed", 0)

        return {
            "total": total,
            "completed": completed,
            "failed": failed,
            "pending": status.get("pending", 0),
            "running": status.get("running", 0),
            "progress_pct": round(((completed + failed) / total * 100) if total > 0 else 0, 1),
            "is_done": (completed + failed) == total,
        }
