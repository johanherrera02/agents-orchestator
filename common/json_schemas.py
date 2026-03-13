"""
JSON schemas for Task Board and Worker Results (§3).
Provides validation and creation helpers for task/result dicts.

NOTE: In v3, persistence is handled by common.db (SQLite).
These schemas serve as Python-side validation before DB writes.
"""
from enum import Enum
from typing import Optional


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ModelHint(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


TASK_REQUIRED_FIELDS = {"id", "persona", "instruction", "wave"}
RESULT_REQUIRED_FIELDS = {"task_id", "status", "summary"}


def create_task(
    task_id: str,
    persona: str,
    instruction: str,
    wave: int,
    files: Optional[list[str]] = None,
    model_hint: str = "medium",
    complexity_score: int = 0,
    depends_on: Optional[list[str]] = None,
    max_retries: int = 3,
    timeout_seconds: int = 300,
) -> dict:
    """Create a task dict for the Task Board."""
    return {
        "id": task_id,
        "persona": persona,
        "status": TaskStatus.PENDING.value,
        "instruction": instruction,
        "files": files or [],
        "model_hint": model_hint,
        "complexity_score": complexity_score,
        "depends_on": depends_on or [],
        "wave": wave,
        "retry_count": 0,
        "max_retries": max_retries,
        "timeout_seconds": timeout_seconds,
    }


def create_result(
    task_id: str,
    status: str,
    summary: str,
    files_modified: Optional[list[str]] = None,
    tokens_used: int = 0,
    error: Optional[str] = None,
) -> dict:
    """Create a result dict from a Worker."""
    # Enforce summary length limit (DB constraint is 500 chars)
    if summary and len(summary) > 500:
        summary = summary[:497] + "..."

    result = {
        "task_id": task_id,
        "status": status,
        "summary": summary,
        "files_modified": files_modified or [],
        "tokens_used": tokens_used,
    }
    if error:
        result["error_detail"] = error
    return result


def validate_task(data: dict) -> bool:
    """Validate a task dict has all required fields and valid values."""
    if not isinstance(data, dict):
        return False
    if not TASK_REQUIRED_FIELDS.issubset(data.keys()):
        return False
    if not isinstance(data.get("persona"), str) or not data["persona"]:
        return False
    if not isinstance(data.get("wave"), int) or data["wave"] < 1:
        return False
    return True


def validate_result(data: dict) -> bool:
    """Validate a result dict has all required fields and valid values."""
    if not isinstance(data, dict):
        return False
    if not RESULT_REQUIRED_FIELDS.issubset(data.keys()):
        return False
    if data.get("status") not in ("completed", "failed"):
        return False
    if data.get("summary") and len(data["summary"]) > 500:
        return False
    return True
