"""
Semantic embedding utilities using sqlite-vec (§2.3).
Provides lazy-loaded model, skill search, semantic cache, and context retrieval.
Replaces the MD5-based cache_utils.py from v2.
"""
import json
import os
import struct
from typing import Optional


# ═══════════════════════════════════════════════════════
# Model Management (lazy-load)
# ═══════════════════════════════════════════════════════

import threading

_MODEL = None
_DEFAULT_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
_MODEL_LOCK = threading.Lock()

def _get_model(model_name: Optional[str] = None):
    """
    Lazy-load the SentenceTransformer model in a thread-safe manner.
    Avoids 3-5s import delay on every invocation and prevents deadlocks.
    """
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            from sentence_transformers import SentenceTransformer
            _MODEL = SentenceTransformer(model_name or _DEFAULT_MODEL)
    return _MODEL


def _serialize(vec: list[float]) -> bytes:
    """Serialize a float vector to bytes for sqlite-vec."""
    return struct.pack(f"{len(vec)}f", *vec)


def _encode(text: str, model_name: Optional[str] = None) -> list[float]:
    """Encode text to embedding vector."""
    return _get_model(model_name).encode(text).tolist()


def is_vec_available(db) -> bool:
    """Check if sqlite-vec virtual tables are initialized."""
    try:
        db.execute("SELECT COUNT(*) FROM skills_vec").fetchone()
        return True
    except Exception:
        return False


# ═══════════════════════════════════════════════════════
# Skills Search
# ═══════════════════════════════════════════════════════


def find_relevant_skills(
    db, task_instruction: str, top_k: int = 3, threshold: float = 0.35
) -> list[dict]:
    """
    Find skills semantically similar to a task instruction.
    Returns list of dicts with: skill_id, path, content, distance.
    Only returns results with distance < threshold (closer = more similar).
    """
    if not is_vec_available(db):
        return []

    query_vec = _encode(task_instruction)
    try:
        rows = db.execute("""
            SELECT m.skill_id, m.path, m.content, v.distance
            FROM skills_vec v
            JOIN skills_meta m ON m.id = v.id
            WHERE embedding MATCH ? AND k = ?
            ORDER BY distance
        """, (_serialize(query_vec), top_k)).fetchall()
        return [dict(r) for r in rows if r["distance"] < threshold]
    except Exception:
        return []


# ═══════════════════════════════════════════════════════
# Semantic Cache
# ═══════════════════════════════════════════════════════


def get_cached_result(
    db, persona: str, instruction: str, threshold: float = 0.92
) -> Optional[dict]:
    """
    Find a cached result semantically similar to the given instruction.
    Returns the result dict if similarity >= threshold, else None.
    """
    if not is_vec_available(db):
        return None

    query = f"{persona}::{instruction}"
    query_vec = _encode(query)
    try:
        row = db.execute("""
            SELECT m.result_json, v.distance
            FROM cache_vec v
            JOIN cache_meta m ON m.id = v.id
            WHERE m.persona = ? AND embedding MATCH ? AND k = 1
            ORDER BY distance
        """, (persona, _serialize(query_vec))).fetchone()

        if row:
            similarity = 1 - row["distance"]
            if similarity >= threshold:
                return json.loads(row["result_json"])
    except Exception:
        pass
    return None


def store_cached_result(
    db, persona: str, instruction: str, result: dict, files: Optional[list[str]] = None
) -> bool:
    """Store a result in the semantic cache."""
    if not is_vec_available(db):
        return False

    query = f"{persona}::{instruction}"
    query_vec = _encode(query)
    try:
        with db:
            db.execute("""
                INSERT INTO cache_meta (query, result_json, persona, files)
                VALUES (?, ?, ?, ?)
            """, (query, json.dumps(result, ensure_ascii=False), persona,
                  json.dumps(files or [])))

            row = db.execute(
                "SELECT last_insert_rowid() as id"
            ).fetchone()

            db.execute("""
                INSERT INTO cache_vec (id, embedding)
                VALUES (?, vec_f32(?))
            """, (row["id"], _serialize(query_vec)))
        return True
    except Exception:
        return False


# ═══════════════════════════════════════════════════════
# Context Retrieval (for Planner)
# ═══════════════════════════════════════════════════════


def retrieve_context(db, query: str, top_k: int = 4) -> list[dict]:
    """
    Retrieve semantically relevant context chunks for the Planner.
    Returns list of dicts with: content, source, distance.
    """
    if not is_vec_available(db):
        return []

    query_vec = _encode(query)
    try:
        rows = db.execute("""
            SELECT m.content, m.source, v.distance
            FROM context_vec v
            JOIN context_meta m ON m.id = v.id
            WHERE embedding MATCH ? AND k = ?
            ORDER BY distance
        """, (_serialize(query_vec), top_k)).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []


def store_context(db, content: str, source: str) -> bool:
    """
    Store a context chunk for future retrieval.

    Args:
        content: Text content to store
        source: Origin type — 'mission_history', 'wave_result', or 'learned_pattern'
    """
    if not is_vec_available(db):
        return False

    embedding = _encode(content)
    try:
        with db:
            db.execute(
                "INSERT INTO context_meta (content, source) VALUES (?, ?)",
                (content, source),
            )
            row = db.execute("SELECT last_insert_rowid() as id").fetchone()
            db.execute(
                "INSERT INTO context_vec (id, embedding) VALUES (?, vec_f32(?))",
                (row["id"], _serialize(embedding)),
            )
        return True
    except Exception:
        return False


# ═══════════════════════════════════════════════════════
# Skills Ingestion
# ═══════════════════════════════════════════════════════


def ingest_skill(db, skill_id: str, skill_path: str, content: str) -> bool:
    """Index a single skill into skills_meta + skills_vec."""
    if not is_vec_available(db):
        return False

    embedding = _encode(content)
    try:
        with db:
            db.execute("""
                INSERT OR REPLACE INTO skills_meta (skill_id, path, content)
                VALUES (?, ?, ?)
            """, (skill_id, skill_path, content))

            row = db.execute(
                "SELECT id FROM skills_meta WHERE skill_id = ?", (skill_id,)
            ).fetchone()

            db.execute("""
                INSERT OR REPLACE INTO skills_vec (id, embedding)
                VALUES (?, vec_f32(?))
            """, (row["id"], _serialize(embedding)))
        return True
    except Exception:
        return False


def ingest_all_skills(db, skills_dir: str) -> int:
    """
    Index all skills from a directory tree.
    Looks for SKILL.md files and indexes parent directory name as skill_id.
    Returns count of skills indexed.
    """
    from pathlib import Path

    count = 0
    for skill_path in Path(skills_dir).rglob("SKILL.md"):
        content = skill_path.read_text(encoding="utf-8")
        skill_id = skill_path.parent.name
        if ingest_skill(db, skill_id, str(skill_path), content):
            count += 1

    return count
