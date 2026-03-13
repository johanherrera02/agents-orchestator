"""
Universal cache using MD5 hashes (§2.3).
Avoids re-calling the LLM for files that haven't changed.
0 tokens, 0 cost on cache hits.
"""
import hashlib
import json
import os
import time
from typing import Optional


DEFAULT_CACHE_DIR = ".agent/cache"
DEFAULT_TTL_SECONDS = 86400  # 24 hours


def _file_hash(file_path: str) -> Optional[str]:
    """Compute MD5 hash of a file's contents."""
    try:
        with open(file_path, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    except (FileNotFoundError, PermissionError):
        return None


def _cache_key(persona: str, file_path: str) -> str:
    """Generate a unique cache key from persona + file path."""
    combined = f"{persona}:{os.path.abspath(file_path)}"
    return hashlib.md5(combined.encode()).hexdigest()


def _cache_path(cache_dir: str, key: str) -> str:
    return os.path.join(cache_dir, f"{key}.json")


def get_cached_result(
    persona: str,
    file_path: str,
    root: str = ".",
    ttl: int = DEFAULT_TTL_SECONDS,
) -> Optional[dict]:
    """
    Retrieve cached result for a persona+file combination.
    Returns None if cache miss, expired, or file has changed.
    """
    cache_dir = os.path.join(root, DEFAULT_CACHE_DIR)
    key = _cache_key(persona, file_path)
    path = _cache_path(cache_dir, key)

    data = _load_cache_entry(path)
    if data is None:
        return None

    # Check TTL
    if time.time() - data.get("timestamp", 0) > ttl:
        return None

    # Check if file changed (hash mismatch = invalidate)
    current_hash = _file_hash(file_path)
    if current_hash is None or current_hash != data.get("file_hash"):
        return None

    return data.get("result")


def set_cached_result(
    persona: str,
    file_path: str,
    result: dict,
    root: str = ".",
) -> bool:
    """Store a result in cache, keyed by persona + file hash."""
    cache_dir = os.path.join(root, DEFAULT_CACHE_DIR)
    key = _cache_key(persona, file_path)
    path = _cache_path(cache_dir, key)

    current_hash = _file_hash(file_path)
    if current_hash is None:
        return False

    entry = {
        "persona": persona,
        "file_path": os.path.abspath(file_path),
        "file_hash": current_hash,
        "timestamp": time.time(),
        "result": result,
    }

    try:
        os.makedirs(cache_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(entry, f, indent=2, ensure_ascii=False)
        return True
    except OSError:
        return False


def get_cache_stats(root: str = ".") -> dict:
    """Return cache statistics: total entries, total size."""
    cache_dir = os.path.join(root, DEFAULT_CACHE_DIR)
    if not os.path.isdir(cache_dir):
        return {"entries": 0, "size_bytes": 0}

    entries = 0
    size_bytes = 0
    for filename in os.listdir(cache_dir):
        if filename.endswith(".json"):
            entries += 1
            size_bytes += os.path.getsize(os.path.join(cache_dir, filename))

    return {"entries": entries, "size_bytes": size_bytes}


def clear_cache(root: str = ".") -> int:
    """Remove all cache entries. Returns count of removed entries."""
    cache_dir = os.path.join(root, DEFAULT_CACHE_DIR)
    if not os.path.isdir(cache_dir):
        return 0

    count = 0
    for filename in os.listdir(cache_dir):
        if filename.endswith(".json"):
            os.remove(os.path.join(cache_dir, filename))
            count += 1
    return count


def _load_cache_entry(path: str) -> Optional[dict]:
    """Load a cache entry from disk."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return None
