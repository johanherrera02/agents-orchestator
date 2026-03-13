"""
Tiered Instructions loader + context pruning (§2.2, §5).
Loads only relevant TIER sections from persona files, reducing token usage ~94%.
"""
import os
import re
from typing import Optional


TIER_PATTERN = re.compile(
    r"<!--\s*TIER:(\w+)\s*-->(.*?)(?=<!--\s*TIER:|\Z)",
    re.DOTALL,
)

DEFAULT_MAX_LINES = 30
DEFAULT_MAX_CHARS = 500


def load_persona(
    persona_name: str,
    tiers: Optional[list[str]] = None,
    personas_dirs: Optional[list[str]] = None,
) -> str:
    """
    Load a persona file, optionally filtering by TIER tags.
    Searches persona directories in order (last wins = override).
    
    Args:
        persona_name: Name of the persona (e.g. "coder", "reviewer")
        tiers: List of tier names to include (e.g. ["core", "controller"])
               If None, loads the entire file.
        personas_dirs: List of directories to search, in order of priority.
                       Later dirs override earlier ones.
    """
    if personas_dirs is None:
        personas_dirs = [
            os.path.expanduser("~/.agents-orchestrator/personas"),
        ]

    content = None
    for dir_path in personas_dirs:
        candidate = os.path.join(dir_path, f"{persona_name}.md")
        if os.path.isfile(candidate):
            with open(candidate, "r", encoding="utf-8") as f:
                content = f.read()

    if content is None:
        return f"[ERROR] Persona '{persona_name}' not found in: {personas_dirs}"

    if tiers is None:
        return content

    return extract_tiers(content, tiers)


def extract_tiers(content: str, tiers: list[str]) -> str:
    """Extract only the specified TIER sections from content."""
    matches = TIER_PATTERN.findall(content)
    if not matches:
        # No TIER tags found, return full content
        return content

    sections = []
    for tier_name, tier_content in matches:
        if tier_name.strip().lower() in [t.lower() for t in tiers]:
            sections.append(tier_content.strip())

    return "\n\n".join(sections) if sections else content


def prune_context(
    text: str,
    max_lines: int = DEFAULT_MAX_LINES,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """
    Aggressively prune text to fit within token budget.
    Keeps first max_lines lines, truncated to max_chars total.
    """
    lines = text.splitlines()[:max_lines]
    result = "\n".join(lines)
    if len(result) > max_chars:
        result = result[:max_chars] + "\n... [truncated]"
    return result


def load_project_context(project_root: str) -> Optional[dict]:
    """
    Load project_context.md and parse YAML-like fields.
    Returns dict with: language, framework, architecture, skills_banks, 
    conventions, enabled, disabled.
    """
    context_path = os.path.join(project_root, ".agent", "project_context.md")
    if not os.path.isfile(context_path):
        return None

    with open(context_path, "r", encoding="utf-8") as f:
        content = f.read()

    context = {
        "language": _extract_field(content, "language"),
        "framework": _extract_field(content, "framework"),
        "architecture": _extract_field(content, "architecture"),
        "skills_banks": _extract_list(content, "skills_banks"),
        "conventions": _extract_bullet_list(content, "Conventions"),
        "enabled": _extract_inline_list(content, "enabled"),
        "disabled": _extract_inline_list(content, "disabled"),
    }
    return context


def _extract_field(content: str, field: str) -> Optional[str]:
    """Extract a simple field: value from content."""
    match = re.search(rf"^{field}:\s*(.+)$", content, re.MULTILINE | re.IGNORECASE)
    return match.group(1).strip() if match else None


def _extract_list(content: str, field: str) -> list[str]:
    """Extract a YAML-style list (lines starting with -)."""
    pattern = rf"^{field}:\s*\n((?:\s+-\s+.+\n?)+)"
    match = re.search(pattern, content, re.MULTILINE | re.IGNORECASE)
    if not match:
        return []
    items = re.findall(r"^\s+-\s+(.+)$", match.group(1), re.MULTILINE)
    return [item.strip().split("#")[0].strip() for item in items]


def _extract_bullet_list(content: str, section: str) -> list[str]:
    """Extract bullet items under a ## Section header."""
    pattern = rf"##\s*{section}\s*\n((?:\s*-\s+.+\n?)+)"
    match = re.search(pattern, content, re.MULTILINE | re.IGNORECASE)
    if not match:
        return []
    return re.findall(r"^\s*-\s+(.+)$", match.group(1), re.MULTILINE)


def _extract_inline_list(content: str, field: str) -> list[str]:
    """Extract an inline list like: enabled: [a, b, c]."""
    match = re.search(
        rf"^{field}:\s*\[([^\]]*)\]", content, re.MULTILINE | re.IGNORECASE
    )
    if not match:
        return []
    return [item.strip() for item in match.group(1).split(",") if item.strip()]
