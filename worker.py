"""
Universal Worker with Persona Injection + Tool-Calling Inverso (§1.1, v3.0).
A single worker that receives its role as a parameter, loads the appropriate
persona, and executes tasks via Python scripts or structured LLM prompts.

v3 changes vs v2:
  - Uses SQLite (common.db) instead of JSON files for state
  - Tool-Calling Inverso: workers pull context with per-persona tools
  - Semantic cache via sqlite-vec instead of MD5
  - File locking via agent_locks table
"""
import json
import os
import subprocess
import sys
from typing import Optional

from common.db import (
    get_db,
    complete_task,
    fail_task,
    increment_retry,
    acquire_lock,
    release_all_locks,
)
from common.embedding_utils import (
    get_cached_result,
    store_cached_result,
)
from common.json_schemas import validate_task, create_result
from common.context_utils import load_persona, prune_context
from common.token_estimator import estimate_tokens
from tools.registry import get_tools_for_persona, get_tool_definitions_for_persona


class Worker:
    """
    Universal Worker that adopts any persona.
    Executes tasks via Python scripts (0 tokens) or prepares LLM prompts.

    In Cloud-IDE mode, the Worker doesn't call LLM APIs directly.
    It prepares structured prompts that the IDE agent processes.
    """

    def __init__(
        self,
        project_root: str = ".",
        personas_dirs: Optional[list[str]] = None,
        skills_dirs: Optional[list[str]] = None,
        agent_dir: Optional[str] = None,
    ):
        self.project_root = os.path.abspath(project_root)
        self.personas_dirs = personas_dirs or [
            os.path.expanduser("~/.agents-orchestrator/personas"),
            os.path.join(self.project_root, ".agent", "personas"),
        ]
        self.skills_dirs = skills_dirs or [
            os.path.expanduser("~/.agents-orchestrator/skills"),
        ]
        self.agent_dir = agent_dir or os.path.join(self.project_root, ".agent")
        self._db = None

    @property
    def db(self):
        """Lazy database connection."""
        if self._db is None:
            self._db = get_db(self.agent_dir)
        return self._db

    def execute(self, task: dict, max_inner_retries: int = 2) -> dict:
        """
        Execute a task with Inner Self-Evaluation Loop (§1.2).
        Tries up to max_inner_retries before reporting failure.

        Args:
            task: Task dict with at minimum: id, persona, instruction, wave
            max_inner_retries: Max self-correction attempts before escalating

        Returns:
            Result dict with: task_id, status, summary, files_modified, tokens_used
        """
        task_id = task.get("id", "UNKNOWN")
        
        if not validate_task(task):
            error_msg = f"Required: {', '.join(['id', 'persona', 'instruction', 'wave'])}"
            summary = "Invalid task: missing required fields"
            if task_id != "UNKNOWN":
                fail_task(self.db, task_id, summary, error_msg)
            return create_result(
                task_id=task_id,
                status="failed",
                summary=summary,
                error=error_msg,
            )

        persona = task["persona"]
        instruction = task["instruction"]

        # 1. Check semantic cache — 0 tokens if hit
        cached = get_cached_result(self.db, persona, instruction)
        if cached:
            complete_task(
                self.db, task_id,
                summary=f"[CACHED] {cached.get('summary', 'from cache')}",
                tokens_used=0,
            )
            return cached

        # 2. Try script execution first (0 tokens)
        script_result = self._try_script_execution(task)
        if script_result is not None:
            complete_task(
                self.db, task_id,
                summary=script_result.get("summary", "Script completed"),
                files_modified=script_result.get("files_modified", []),
                tokens_used=0,
            )
            # Cache the result for future similar tasks
            store_cached_result(
                self.db, persona, instruction, script_result,
                files=task.get("files", []),
            )
            return script_result

        # 3. Acquire locks on target files
        files_to_lock = task.get("files", [])
        for fpath in files_to_lock:
            if not acquire_lock(self.db, fpath, task_id):
                error_msg = f"File {fpath} is locked by another worker"
                summary = "Could not acquire lock"
                fail_task(self.db, task_id, summary, error_msg)
                return create_result(
                    task_id=task_id,
                    status="failed",
                    summary=summary,
                    error=error_msg,
                )

        # 4. Inner Self-Evaluation Loop
        try:
            result = None
            for attempt in range(1, max_inner_retries + 1):
                result = self._execute_llm(task, attempt)

                if result.get("status") == "completed":
                    # Cache and persist
                    complete_task(
                        self.db, task_id,
                        summary=result.get("summary", ""),
                        files_modified=result.get("files_modified", []),
                        tokens_used=result.get("tokens_used", 0),
                    )
                    store_cached_result(
                        self.db, persona, instruction, result,
                        files=task.get("files", []),
                    )
                    return result

                # Auto-correction: retry with feedback
                if attempt < max_inner_retries:
                    task["_previous_feedback"] = result.get("summary", "")

            # All retries exhausted → report failure
            fail_task(
                self.db, task_id,
                summary=result.get("summary", "Max inner retries exceeded") if result else "No result",
                error_detail=result.get("error_detail") if result else None,
            )
            return result or create_result(
                task_id=task_id, status="failed",
                summary="Max inner retries exceeded",
            )

        finally:
            # Always release locks
            release_all_locks(self.db, task_id)

    def _try_script_execution(self, task: dict) -> Optional[dict]:
        """
        Attempt to execute a skill's Python script.
        Returns None if no script found (fall through to LLM).
        """
        persona = task["persona"]
        for skills_dir in self.skills_dirs:
            script_dir = os.path.join(skills_dir, persona, "scripts")
            if os.path.isdir(script_dir):
                for script_file in sorted(os.listdir(script_dir)):
                    if script_file.endswith(".py"):
                        script_path = os.path.join(script_dir, script_file)
                        return self._run_script(task["id"], script_path, task)
        return None

    def _run_script(self, task_id: str, script_path: str, task: dict) -> dict:
        """Run a Python script and capture its output."""
        try:
            env = os.environ.copy()
            env["TASK_JSON"] = json.dumps(task, ensure_ascii=False)
            env["PROJECT_ROOT"] = self.project_root

            result = subprocess.run(
                [sys.executable, script_path],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                timeout=task.get("timeout_seconds", 300),
                env=env,
            )

            if result.returncode == 0:
                try:
                    return json.loads(result.stdout)
                except json.JSONDecodeError:
                    return create_result(
                        task_id=task_id,
                        status="completed",
                        summary=prune_context(result.stdout, max_chars=500),
                    )
            else:
                return create_result(
                    task_id=task_id,
                    status="failed",
                    summary=f"Script failed: {prune_context(result.stderr, max_chars=300)}",
                    error=result.stderr[:500],
                )

        except subprocess.TimeoutExpired:
            return create_result(
                task_id=task_id,
                status="failed",
                summary=f"Script timed out after {task.get('timeout_seconds', 300)}s",
            )
        except Exception as e:
            return create_result(
                task_id=task_id,
                status="failed",
                summary=f"Script error: {str(e)[:200]}",
            )

    def _execute_llm(self, task: dict, attempt: int) -> dict:
        """
        Prepare the LLM prompt for this task.
        Returns the prompt components for the IDE agent to execute.

        NOTE: In the Cloud-IDE model, this doesn't call an API directly.
        Instead, it prepares a structured prompt that the IDE agent processes.
        """
        persona = task["persona"]
        task_id = task["id"]

        # 1. Load persona with relevant tiers
        tiers = self._infer_tiers(task)
        system_prompt = load_persona(
            persona, tiers=tiers, personas_dirs=self.personas_dirs
        )

        # 2. Build minimal task context (Tool-Calling Inverso: pull, not push)
        task_context = (
            f"## Tarea: {task_id}\n"
            f"**Instrucción:** {task['instruction']}\n"
        )

        if task.get("files"):
            task_context += f"**Archivos relevantes:** {', '.join(task['files'])}\n"

        if task.get("_previous_feedback"):
            task_context += f"\n**Feedback previo (intento {attempt}):** {task['_previous_feedback']}\n"

        # 3. Get available tools for this persona
        tool_defs = get_tool_definitions_for_persona(persona)

        # 4. Build the structured prompt
        estimated_tokens = estimate_tokens(system_prompt + task_context)

        prompt_package = {
            "task_id": task_id,
            "persona": persona,
            "system_prompt": system_prompt,
            "user_prompt": task_context,
            "tools": tool_defs,
            "model_hint": task.get("model_hint", "medium"),
            "estimated_tokens": estimated_tokens,
            "attempt": attempt,
        }

        # In a real execution, the IDE/orchestrator would:
        # 1. Send this to the cloud model with function-calling enabled
        # 2. Execute any tool-calls locally
        # 3. Return the final result

        # For now, return the prompt package as the "result"
        # The orchestrator or IDE integration layer handles actual LLM calls
        return {
            "task_id": task_id,
            "status": "completed",
            "summary": f"[LLM prompt prepared] {task['instruction'][:200]}",
            "prompt_package": prompt_package,
            "tokens_used": estimated_tokens,
            "files_modified": [],
        }

    def _infer_tiers(self, task: dict) -> list[str]:
        """Infer which instruction tiers are relevant for this task."""
        tiers = ["core"]  # Always include core

        instruction = task.get("instruction", "").lower()
        files = " ".join(task.get("files", [])).lower()
        combined = instruction + " " + files

        tier_keywords = {
            "controller": ["controller", "endpoint", "rest", "api", "route", "handler"],
            "service": ["service", "business", "logic", "use case", "usecase"],
            "repository": ["repository", "dao", "database", "query", "sql", "crud"],
            "security": ["security", "auth", "permission", "token", "jwt", "oauth"],
            "test": ["test", "spec", "coverage", "mock", "assert", "junit", "pytest"],
            "config": ["config", "properties", "yaml", "yml", "environment", "settings"],
        }

        for tier, keywords in tier_keywords.items():
            if any(kw in combined for kw in keywords):
                tiers.append(tier)

        return tiers


# CLI entry point
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Universal Worker v3")
    parser.add_argument("--task-json", required=True, help="Task as JSON string")
    parser.add_argument("--project", default=".", help="Project root directory")
    parser.add_argument("--agent-dir", default=None, help="Path to .agent/ directory")

    args = parser.parse_args()

    try:
        task_data = json.loads(args.task_json)
    except json.JSONDecodeError:
        print(json.dumps({"error": f"Invalid JSON: {args.task_json[:100]}"}))
        sys.exit(1)

    worker = Worker(project_root=args.project, agent_dir=args.agent_dir)
    result = worker.execute(task_data)
    print(json.dumps(result, indent=2, ensure_ascii=False))
