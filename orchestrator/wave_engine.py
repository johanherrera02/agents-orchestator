"""
Wave Engine (§4).
Executes tasks within a wave using ThreadPoolExecutor for parallelism.
Tasks are claimed atomically and prioritized by complexity_score DESC.
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, Future
from typing import Optional

# Add framework root to path for imports
sys.path.insert(0, os.path.expanduser("~/.agents-orchestrator"))

from common.db import get_db, init_schema, claim_next_task, get_wave_status
from worker import Worker


class WaveEngine:
    """
    Executes waves of tasks with controlled parallelism.

    Key behaviors:
      - Tasks are claimed atomically (no race conditions via SQLite WAL)
      - Higher complexity_score tasks start first
      - DAG dependencies are respected (a task won't run until deps complete)
      - Failed tasks don't block independent tasks
    """

    def __init__(
        self,
        project_root: str = ".",
        agent_dir: Optional[str] = None,
        max_workers: int = 3,
    ):
        self.project_root = os.path.abspath(project_root)
        self.agent_dir = agent_dir or os.path.join(self.project_root, ".agent")
        self.max_workers = max_workers
        self._db = None

    @property
    def db(self):
        """Lazy database connection."""
        if self._db is None:
            self._db = get_db(self.agent_dir)
        return self._db

    def run_wave(self, wave: int) -> dict:
        """
        Execute all tasks in a wave with parallel workers.

        Flow:
          1. Claim next available task (atomic, complexity DESC)
          2. Submit to thread pool
          3. When a task completes, it may unlock dependent tasks
          4. Repeat until no more tasks can be claimed

        Returns dict with: wave, results, status_summary, elapsed_seconds.
        """
        results = {}
        start_time = time.time()

        worker = Worker(
            project_root=self.project_root,
            agent_dir=self.agent_dir,
        )

        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            futures: dict[Future, str] = {}

            while True:
                # Try to claim a task
                task = claim_next_task(self.db, wave)

                if task is not None:
                    # Submit task to thread pool
                    future = pool.submit(worker.execute, task)
                    futures[future] = task["id"]
                    continue

                # No task available — either all done or waiting on dependencies
                if not futures:
                    break  # Nothing running and nothing to claim → wave complete

                # Wait for at least one task to complete (may unlock dependencies)
                done_futures = set()
                for future in as_completed(futures):
                    task_id = futures[future]
                    try:
                        result = future.result(timeout=300)
                        results[task_id] = result
                    except Exception as e:
                        import traceback
                        traceback.print_exc()
                        print(f"ERROR EN WAVE_ENGINE PARA {task_id}: {e}")
                        error_msg = f"Worker exception: {str(e)[:200]}"
                        from common.db import fail_task
                        try:
                            fail_task(self.db, task_id, error_msg, str(e))
                        except Exception as dbe:
                            print(f"FAILED TO fail_task: {dbe}")
                        results[task_id] = {
                            "task_id": task_id,
                            "status": "failed",
                            "summary": error_msg,
                        }
                    done_futures.add(future)
                    break  # Process one completion, then try claiming more tasks

                # Remove completed futures
                for f in done_futures:
                    del futures[f]

            # Collect any remaining futures
            for future in as_completed(futures):
                task_id = futures[future]
                try:
                    result = future.result(timeout=300)
                    results[task_id] = result
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    print(f"ERROR EN WAVE_ENGINE (final) PARA {task_id}: {e}")
                    error_msg = f"Worker exception: {str(e)[:200]}"
                    from common.db import fail_task
                    try:
                        fail_task(self.db, task_id, error_msg, str(e))
                    except Exception as dbe:
                        print(f"FAILED TO fail_task: {dbe}")
                    results[task_id] = {
                        "task_id": task_id,
                        "status": "failed",
                        "summary": error_msg,
                    }

        elapsed = time.time() - start_time
        status = get_wave_status(self.db, wave)

        return {
            "wave": wave,
            "results": results,
            "status_summary": status,
            "elapsed_seconds": round(elapsed, 2),
            "tasks_completed": status.get("completed", 0),
            "tasks_failed": status.get("failed", 0),
        }

    def run_wave_sequential(self, wave: int) -> dict:
        """
        Execute a wave sequentially (for debugging or single-threading).
        Same as run_wave but without ThreadPoolExecutor.
        """
        results = {}
        start_time = time.time()

        worker = Worker(
            project_root=self.project_root,
            agent_dir=self.agent_dir,
        )

        while True:
            task = claim_next_task(self.db, wave)
            if task is None:
                break

            try:
                result = worker.execute(task)
                results[task["id"]] = result
            except Exception as e:
                results[task["id"]] = {
                    "task_id": task["id"],
                    "status": "failed",
                    "summary": f"Worker exception: {str(e)[:200]}",
                }

        elapsed = time.time() - start_time
        status = get_wave_status(self.db, wave)

        return {
            "wave": wave,
            "results": results,
            "status_summary": status,
            "elapsed_seconds": round(elapsed, 2),
            "tasks_completed": status.get("completed", 0),
            "tasks_failed": status.get("failed", 0),
        }


def format_wave_report(wave_result: dict) -> str:
    """Format a human-readable wave execution report."""
    lines = [
        f"═══ Oleada {wave_result['wave']} — Resultados ═══",
        f"⏱  Tiempo: {wave_result['elapsed_seconds']}s",
        f"✅ Completadas: {wave_result['tasks_completed']}",
        f"❌ Fallidas: {wave_result['tasks_failed']}",
        "",
    ]

    for task_id, result in wave_result.get("results", {}).items():
        status = result.get("status", "unknown")
        icon = "✅" if status == "completed" else "❌"
        summary = result.get("summary", "N/A")
        lines.append(f"  {icon} {task_id}: {summary[:100]}")

    return "\n".join(lines)
