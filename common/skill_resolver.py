"""
Skill Resolver — Resolución de skills en 3 niveles (§9.2).

Prioridad:
  1. Core: ~/.agents-orchestrator/skills/ (framework)
  2. Banks: rutas configuradas en project_context.md (organizacionales)
  3. Learned: {project}/.agent/skills/learned/ (auto-aprendidos)

El nivel 3 usa búsqueda semántica (find_relevant_skills) cuando
sqlite-vec está disponible, cayendo a búsqueda por nombre como fallback.
"""
import json
import os
from pathlib import Path
from typing import Optional

FRAMEWORK_SKILLS_DIR = os.path.expanduser("~/.agents-orchestrator/skills")


def resolve_skill(
    skill_name: str,
    project_root: str = ".",
    additional_banks: Optional[list[str]] = None,
) -> Optional[dict]:
    """
    Find a skill by name across all 3 resolution levels.

    Returns dict with: name, path, level, content (SKILL.md content).
    Returns None if not found.
    """
    # Level 1: Core (framework)
    result = _search_dir(skill_name, FRAMEWORK_SKILLS_DIR, level="core")
    if result:
        return result

    # Level 2: Banks (organizational, from project_context.md + additional)
    banks = _load_banks(project_root)
    if additional_banks:
        banks.extend(additional_banks)

    for bank_dir in banks:
        result = _search_dir(skill_name, bank_dir, level="bank")
        if result:
            return result

    # Level 3: Learned (project-specific)
    learned_dir = os.path.join(os.path.abspath(project_root), ".agent", "skills", "learned")
    result = _search_dir(skill_name, learned_dir, level="learned")
    if result:
        return result

    return None


def resolve_skill_semantic(
    description: str,
    project_root: str = ".",
    db=None,
    top_k: int = 3,
) -> list[dict]:
    """
    Find skills semantically similar to a description.
    Uses sqlite-vec if available, falls back to keyword matching.

    Returns list of dicts with: name, path, level, content, distance.
    """
    # Try semantic search first (sqlite-vec)
    if db is not None:
        try:
            from common.embedding_utils import find_relevant_skills
            results = find_relevant_skills(db, description, top_k=top_k)
            if results:
                return [
                    {
                        "name": r["skill_id"],
                        "path": r["path"],
                        "level": _infer_level(r["path"], project_root),
                        "content": r["content"],
                        "distance": r["distance"],
                    }
                    for r in results
                ]
        except Exception:
            pass

    # Fallback: keyword matching across all levels
    return _keyword_search(description, project_root, top_k)


def list_all_skills(
    project_root: str = ".",
    additional_banks: Optional[list[str]] = None,
) -> list[dict]:
    """
    List all available skills across all 3 levels.
    Returns list of dicts with: name, path, level, description.
    """
    skills = []

    # Level 1: Core
    skills.extend(_list_skills_in_dir(FRAMEWORK_SKILLS_DIR, level="core"))

    # Level 2: Banks
    banks = _load_banks(project_root)
    if additional_banks:
        banks.extend(additional_banks)
    for bank_dir in banks:
        skills.extend(_list_skills_in_dir(bank_dir, level="bank"))

    # Level 3: Learned
    learned_dir = os.path.join(os.path.abspath(project_root), ".agent", "skills", "learned")
    skills.extend(_list_skills_in_dir(learned_dir, level="learned"))

    return skills


# ═══════════════════════════════════════════════
# Internal Helpers
# ═══════════════════════════════════════════════


def _search_dir(skill_name: str, base_dir: str, level: str) -> Optional[dict]:
    """Search for a skill by name in a directory."""
    skill_dir = os.path.join(base_dir, skill_name)
    skill_md = os.path.join(skill_dir, "SKILL.md")

    if os.path.isfile(skill_md):
        content = Path(skill_md).read_text(encoding="utf-8")
        return {
            "name": skill_name,
            "path": skill_md,
            "level": level,
            "content": content,
        }
    return None


def _list_skills_in_dir(base_dir: str, level: str) -> list[dict]:
    """List all skills in a directory (each subdirectory with SKILL.md)."""
    skills = []
    if not os.path.isdir(base_dir):
        return skills

    for entry in sorted(os.listdir(base_dir)):
        skill_md = os.path.join(base_dir, entry, "SKILL.md")
        if os.path.isfile(skill_md):
            description = _extract_description(skill_md)
            skills.append({
                "name": entry,
                "path": skill_md,
                "level": level,
                "description": description,
            })

    return skills


def _extract_description(skill_md_path: str) -> str:
    """Extract description from SKILL.md YAML frontmatter."""
    try:
        content = Path(skill_md_path).read_text(encoding="utf-8")
        if content.startswith("---"):
            end = content.index("---", 3)
            frontmatter = content[3:end]
            for line in frontmatter.strip().split("\n"):
                if line.strip().startswith("description:"):
                    return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return ""


def _load_banks(project_root: str) -> list[str]:
    """Load skills bank paths from project_context.md."""
    context_path = os.path.join(os.path.abspath(project_root), ".agent", "project_context.md")
    banks = []

    if not os.path.isfile(context_path):
        return banks

    try:
        content = Path(context_path).read_text(encoding="utf-8")
        in_banks_section = False
        for line in content.split("\n"):
            stripped = line.strip()
            if "skills_banks:" in stripped:
                in_banks_section = True
                continue
            if in_banks_section:
                if stripped.startswith("- ") and not stripped.startswith("- #"):
                    path = stripped[2:].strip()
                    # Expand ~ and resolve relative paths
                    path = os.path.expanduser(path)
                    if not os.path.isabs(path):
                        path = os.path.join(os.path.abspath(project_root), path)
                    if os.path.isdir(path):
                        banks.append(path)
                elif stripped and not stripped.startswith("#"):
                    break  # End of banks section
    except Exception:
        pass

    return banks


def _infer_level(path: str, project_root: str) -> str:
    """Infer the resolution level from a skill path."""
    if FRAMEWORK_SKILLS_DIR in path:
        return "core"
    learned_dir = os.path.join(os.path.abspath(project_root), ".agent", "skills", "learned")
    if learned_dir in path:
        return "learned"
    return "bank"


def _keyword_search(description: str, project_root: str, top_k: int) -> list[dict]:
    """
    Fallback keyword-based search when sqlite-vec is not available.
    Scores skills by counting keyword matches in their SKILL.md content.
    """
    all_skills = list_all_skills(project_root)
    keywords = set(description.lower().split())

    scored = []
    for skill in all_skills:
        try:
            content = Path(skill["path"]).read_text(encoding="utf-8").lower()
            score = sum(1 for kw in keywords if kw in content)
            if score > 0:
                scored.append({
                    **skill,
                    "content": Path(skill["path"]).read_text(encoding="utf-8"),
                    "distance": 1.0 / (1.0 + score),  # Lower = more relevant
                })
        except Exception:
            continue

    scored.sort(key=lambda x: x["distance"])
    return scored[:top_k]
