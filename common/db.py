"""
SQLite database management for agent.db (§3, §2.3).
Handles schema initialization, WAL mode, and connection management.
All operational state and semantic memory live in this single file.
"""
import json
import os
import sqlite3
from typing import Optional


def get_db(agent_dir: str) -> sqlite3.Connection:
    """
    Get a connection to agent.db with WAL mode and recommended pragmas.

    Args:
        agent_dir: Path to the .agent/ directory (e.g. "/path/to/project/.agent")
    """
    os.makedirs(agent_dir, exist_ok=True)
    db_path = os.path.join(agent_dir, "agent.db")
    db = sqlite3.connect(db_path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=5000")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def init_schema(db: sqlite3.Connection) -> None:
    """
    Initialize the complete schema for agent.db.
    Safe to call multiple times (uses IF NOT EXISTS).

    Tables:
      Operational (§3):
        - tasks: Task Board
        - dag_edges: DAG dependencies
        - task_results: Worker results (Event Bus)
        - agent_locks: File-level mutex

      Semantic (§2.3 — requires sqlite-vec extension):
        - skills_meta / skills_vec: Indexed skills for semantic search
        - cache_meta / cache_vec: Semantic cache of LLM results
        - context_meta / context_vec: Mission history chunks
    """
    # ═══════════════════════════════════════════════
    # Operational Tables
    # ═══════════════════════════════════════════════

    db.executescript("""
        -- Task Board: one row per task
        CREATE TABLE IF NOT EXISTS tasks (
            id              TEXT PRIMARY KEY,
            persona         TEXT NOT NULL,
            status          TEXT NOT NULL DEFAULT 'pending'
                            CHECK(status IN ('pending','running','completed','failed')),
            instruction     TEXT NOT NULL,
            files           TEXT,
            model_hint      TEXT,
            complexity_score INTEGER DEFAULT 0,
            wave            INTEGER NOT NULL,
            retry_count     INTEGER DEFAULT 0,
            max_retries     INTEGER DEFAULT 3,
            timeout_seconds INTEGER DEFAULT 300,
            created_at      TEXT DEFAULT (datetime('now')),
            updated_at      TEXT DEFAULT (datetime('now'))
        );

        -- DAG edges: explicit dependency graph
        CREATE TABLE IF NOT EXISTS dag_edges (
            task_id         TEXT NOT NULL,
            depends_on_id   TEXT NOT NULL,
            PRIMARY KEY (task_id, depends_on_id),
            FOREIGN KEY (task_id) REFERENCES tasks(id),
            FOREIGN KEY (depends_on_id) REFERENCES tasks(id)
        );

        -- Event Bus: Worker results
        CREATE TABLE IF NOT EXISTS task_results (
            task_id         TEXT PRIMARY KEY,
            status          TEXT NOT NULL,
            summary         TEXT CHECK(length(summary) <= 500),
            files_modified  TEXT,
            tokens_used     INTEGER DEFAULT 0,
            error_detail    TEXT,
            completed_at    TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (task_id) REFERENCES tasks(id)
        );

        -- File-level mutex: prevents two Workers from editing the same file
        CREATE TABLE IF NOT EXISTS agent_locks (
            file_path       TEXT PRIMARY KEY,
            locked_by       TEXT NOT NULL,
            acquired_at     TEXT DEFAULT (datetime('now'))
        );

        -- Mission state: tracks current mission for cross-chat recovery
        CREATE TABLE IF NOT EXISTS mission_state (
            key             TEXT PRIMARY KEY,
            value           TEXT NOT NULL,
            updated_at      TEXT DEFAULT (datetime('now'))
        );
    """)

    # ═══════════════════════════════════════════════
    # Semantic Tables (metadata — regular tables)
    # ═══════════════════════════════════════════════

    db.executescript("""
        -- Skills metadata
        CREATE TABLE IF NOT EXISTS skills_meta (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            skill_id    TEXT UNIQUE NOT NULL,
            path        TEXT NOT NULL,
            content     TEXT NOT NULL
        );

        -- Cache metadata
        CREATE TABLE IF NOT EXISTS cache_meta (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            query       TEXT NOT NULL,
            result_json TEXT NOT NULL,
            persona     TEXT NOT NULL,
            files       TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        -- Context/history metadata
        CREATE TABLE IF NOT EXISTS context_meta (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            content     TEXT NOT NULL,
            source      TEXT NOT NULL
        );
    """)

    db.commit()


def init_vec_tables(db: sqlite3.Connection, dimensions: int = 384) -> bool:
    """
    Initialize sqlite-vec virtual tables for semantic search.
    Returns True if successful, False if sqlite-vec is not available.

    Args:
        db: SQLite connection (must have schema already initialized)
        dimensions: Embedding dimensions (384 for MiniLM, 768 for mpnet)
    """
    try:
        import sqlite_vec  # noqa: F401
        db.enable_load_extension(True)
        sqlite_vec.load(db)

        db.executescript(f"""
            CREATE VIRTUAL TABLE IF NOT EXISTS skills_vec USING vec0(
                id          INTEGER PRIMARY KEY,
                embedding   FLOAT[{dimensions}]
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS cache_vec USING vec0(
                id          INTEGER PRIMARY KEY,
                embedding   FLOAT[{dimensions}]
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS context_vec USING vec0(
                id          INTEGER PRIMARY KEY,
                embedding   FLOAT[{dimensions}]
            );
        """)
        db.commit()
        return True

    except (ImportError, Exception) as e:
        # sqlite-vec not installed — semantic features disabled
        print(f"⚠️  sqlite-vec no disponible: {e}")
        print("   Instalar con: pip install sqlite-vec")
        print("   Las features semánticas (caché, skill search) estarán deshabilitadas.")
        return False


# ═══════════════════════════════════════════════════════
# Task Board Operations
# ═══════════════════════════════════════════════════════


def insert_task(
    db: sqlite3.Connection,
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
) -> None:
    """Insert a task into the Task Board with its dependencies."""
    with db:
        db.execute("""
            INSERT INTO tasks (id, persona, instruction, wave, files,
                               model_hint, complexity_score, max_retries, timeout_seconds)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            task_id, persona, instruction, wave,
            json.dumps(files or []),
            model_hint, complexity_score, max_retries, timeout_seconds,
        ))

        for dep_id in (depends_on or []):
            db.execute(
                "INSERT INTO dag_edges (task_id, depends_on_id) VALUES (?, ?)",
                (task_id, dep_id),
            )


def claim_next_task(db: sqlite3.Connection, wave: int) -> Optional[dict]:
    """
    Atomically claim the next available task for a wave.
    Prioritizes tasks with higher complexity_score (start heavy first).
    Returns None if no tasks are available.
    """
    with db:
        row = db.execute("""
            SELECT t.* FROM tasks t
            WHERE t.wave = ? AND t.status = 'pending'
              AND NOT EXISTS (
                  SELECT 1 FROM dag_edges e
                  JOIN tasks dep ON e.depends_on_id = dep.id
                  WHERE e.task_id = t.id AND dep.status != 'completed'
              )
            ORDER BY t.complexity_score DESC
            LIMIT 1
        """, (wave,)).fetchone()

        if row:
            db.execute(
                "UPDATE tasks SET status='running', updated_at=datetime('now') WHERE id=?",
                (row["id"],),
            )
            result = dict(row)
            # Deserialize JSON fields
            if result.get("files"):
                try:
                    result["files"] = json.loads(result["files"])
                except (json.JSONDecodeError, TypeError):
                    result["files"] = []
            return result
    return None


def complete_task(
    db: sqlite3.Connection,
    task_id: str,
    summary: str,
    files_modified: Optional[list[str]] = None,
    tokens_used: int = 0,
) -> None:
    """Mark a task as completed and store its result."""
    # Truncate summary to 500 chars (enforced by DB constraint too)
    if summary and len(summary) > 500:
        summary = summary[:497] + "..."

    with db:
        db.execute(
            "UPDATE tasks SET status='completed', updated_at=datetime('now') WHERE id=?",
            (task_id,),
        )
        db.execute("""
            INSERT OR REPLACE INTO task_results (task_id, status, summary, files_modified, tokens_used)
            VALUES (?, 'completed', ?, ?, ?)
        """, (task_id, summary, json.dumps(files_modified or []), tokens_used))


def fail_task(
    db: sqlite3.Connection,
    task_id: str,
    summary: str,
    error_detail: Optional[str] = None,
) -> None:
    """Mark a task as failed and store error details."""
    if summary and len(summary) > 500:
        summary = summary[:497] + "..."

    with db:
        db.execute(
            "UPDATE tasks SET status='failed', updated_at=datetime('now') WHERE id=?",
            (task_id,),
        )
        db.execute("""
            INSERT OR REPLACE INTO task_results (task_id, status, summary, error_detail)
            VALUES (?, 'failed', ?, ?)
        """, (task_id, summary, error_detail))


def increment_retry(db: sqlite3.Connection, task_id: str) -> int:
    """Increment retry count and return new value."""
    with db:
        db.execute("""
            UPDATE tasks SET retry_count = retry_count + 1,
                             status = 'pending',
                             updated_at = datetime('now')
            WHERE id = ?
        """, (task_id,))
        row = db.execute(
            "SELECT retry_count, max_retries FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        return row["retry_count"] if row else -1


def get_wave_status(db: sqlite3.Connection, wave: int) -> dict:
    """Get status summary for a wave."""
    rows = db.execute("""
        SELECT status, COUNT(*) as cnt FROM tasks WHERE wave = ? GROUP BY status
    """, (wave,)).fetchall()
    return {row["status"]: row["cnt"] for row in rows}


# ═══════════════════════════════════════════════════════
# File Locking
# ═══════════════════════════════════════════════════════


def acquire_lock(db: sqlite3.Connection, file_path: str, task_id: str) -> bool:
    """Try to acquire a lock on a file. Returns True if successful."""
    try:
        with db:
            db.execute(
                "INSERT INTO agent_locks (file_path, locked_by) VALUES (?, ?)",
                (file_path, task_id),
            )
        return True
    except sqlite3.IntegrityError:
        return False  # Already locked


def release_lock(db: sqlite3.Connection, file_path: str, task_id: str) -> bool:
    """Release a lock on a file. Only the owner can release it."""
    with db:
        cursor = db.execute(
            "DELETE FROM agent_locks WHERE file_path = ? AND locked_by = ?",
            (file_path, task_id),
        )
    return cursor.rowcount > 0


def release_all_locks(db: sqlite3.Connection, task_id: str) -> int:
    """Release all locks held by a task. Returns count of released locks."""
    with db:
        cursor = db.execute(
            "DELETE FROM agent_locks WHERE locked_by = ?", (task_id,)
        )
    return cursor.rowcount
