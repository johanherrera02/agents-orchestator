"""
Tool Registry for Tool-Calling Inverso (§1.1).
Provides deterministic tools (0 LLM tokens) that Workers invoke
via cloud model function-calling to fetch context on-demand.
"""
import subprocess
from pathlib import Path
from typing import Optional


# ═══════════════════════════════════════════════════════
# Implemented Tools
# ═══════════════════════════════════════════════════════


def get_function_signature(func_name: str, project_root: str) -> str:
    """
    Extract function signatures matching the name.
    MVP uses grep; should evolve to AST parsers per language
    via a future 'code-inspector' skill.

    Returns matching lines (max 500 chars).
    """
    try:
        result = subprocess.run(
            ["grep", "-rn",
             f"def {func_name}\\|function {func_name}\\|"
             f"public.*{func_name}\\|private.*{func_name}\\|"
             f"protected.*{func_name}",
             project_root],
            capture_output=True, text=True, timeout=10,
        )
        return result.stdout[:500] if result.stdout else f"No matches for '{func_name}'"
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return f"Error: could not search for '{func_name}'"


def get_file_context(path: str, start: int, end: int) -> str:
    """
    Read specific lines from a file.
    The Worker requests only the lines it needs (pull, not push).

    Args:
        path: Absolute or relative file path
        start: Start line (1-indexed, inclusive)
        end: End line (1-indexed, inclusive)
    """
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        selected = lines[max(0, start - 1):end]
        return "\n".join(selected)
    except (FileNotFoundError, PermissionError) as e:
        return f"Error reading {path}: {e}"


def get_related_skill(description: str, db=None) -> str:
    """
    Find the most relevant skill for a task description using semantic search.
    Falls back to empty string if no match or sqlite-vec unavailable.
    """
    if db is None:
        return ""
    try:
        from common.embedding_utils import find_relevant_skills
        skills = find_relevant_skills(db, description, top_k=1)
        return skills[0]["content"] if skills else ""
    except Exception:
        return ""


# ═══════════════════════════════════════════════════════
# Stub Tools (pendientes de implementación completa)
# ═══════════════════════════════════════════════════════


def get_dependencies(class_name: str, project_root: str = ".") -> str:
    """[STUB] Get import tree and dependencies for a class."""
    try:
        result = subprocess.run(
            ["grep", "-rn", f"import.*{class_name}\\|from.*{class_name}", project_root],
            capture_output=True, text=True, timeout=10,
        )
        return result.stdout[:500] if result.stdout else f"No imports found for '{class_name}'"
    except Exception:
        return f"Error searching dependencies for '{class_name}'"


def get_existing_tests(class_name: str, project_root: str = ".") -> str:
    """[STUB] Get existing test files/methods for a class."""
    try:
        result = subprocess.run(
            ["grep", "-rn", f"class.*Test.*{class_name}\\|def test.*{class_name.lower()}",
             project_root],
            capture_output=True, text=True, timeout=10,
        )
        return result.stdout[:500] if result.stdout else f"No tests found for '{class_name}'"
    except Exception:
        return f"Error searching tests for '{class_name}'"


def get_test_coverage(class_name: str, project_root: str = ".") -> str:
    """[STUB] Get test coverage for a class. Requires coverage tool."""
    return f"Coverage data not available for '{class_name}'. Run coverage first."


def get_git_diff(file_path: str) -> str:
    """[STUB] Get git diff for a specific file."""
    try:
        result = subprocess.run(
            ["git", "diff", "--", file_path],
            capture_output=True, text=True, timeout=10,
        )
        return result.stdout[:1000] if result.stdout else "No changes"
    except Exception:
        return f"Error getting diff for '{file_path}'"


def get_lint_report(file_path: str) -> str:
    """[STUB] Get lint report for a file. Auto-detects linter by extension."""
    ext = Path(file_path).suffix
    linter_map = {
        ".py": ["pylint", "--output-format=text", "--score=no"],
        ".java": ["checkstyle", "-c", "/google_checks.xml"],
        ".js": ["eslint", "--format", "compact"],
        ".ts": ["eslint", "--format", "compact"],
    }
    cmd = linter_map.get(ext)
    if not cmd:
        return f"No linter configured for {ext} files"
    try:
        result = subprocess.run(
            cmd + [file_path],
            capture_output=True, text=True, timeout=30,
        )
        return (result.stdout + result.stderr)[:1000]
    except Exception:
        return f"Linter not available for '{file_path}'"


def get_existing_docs(path: str) -> str:
    """[STUB] Get existing documentation for a file or module."""
    doc_candidates = [
        Path(path).with_suffix(".md"),
        Path(path).parent / "README.md",
        Path(path).parent / "docs" / Path(path).with_suffix(".md").name,
    ]
    for doc_path in doc_candidates:
        if doc_path.is_file():
            content = doc_path.read_text(encoding="utf-8")
            return content[:1000]
    return f"No documentation found for '{path}'"


# ═══════════════════════════════════════════════════════
# Registry
# ═══════════════════════════════════════════════════════

# Complete registry of all tools (implemented + stubs)
TOOL_REGISTRY = {
    # ✅ Fully implemented
    "get_function_signature": get_function_signature,
    "get_file_context": get_file_context,
    "get_related_skill": get_related_skill,
    # ⚠️ Stubs (basic grep-based, to be improved)
    "get_dependencies": get_dependencies,
    "get_existing_tests": get_existing_tests,
    "get_test_coverage": get_test_coverage,
    "get_git_diff": get_git_diff,
    "get_lint_report": get_lint_report,
    "get_existing_docs": get_existing_docs,
}

# Tools available per persona (§1.1)
PERSONA_TOOLS = {
    "coder": [
        "get_function_signature",
        "get_file_context",
        "get_related_skill",
        "get_dependencies",
    ],
    "tester": [
        "get_function_signature",
        "get_existing_tests",
        "get_test_coverage",
    ],
    "reviewer": [
        "get_file_context",
        "get_git_diff",
        "get_lint_report",
    ],
    "documenter": [
        "get_function_signature",
        "get_existing_docs",
    ],
    "evaluator": [
        "get_file_context",
        "get_function_signature",
    ],
}


def get_tools_for_persona(persona: str) -> dict:
    """
    Get the tool functions available for a specific persona.
    Returns a dict of {tool_name: callable}.
    """
    tool_names = PERSONA_TOOLS.get(persona, [])
    return {name: TOOL_REGISTRY[name] for name in tool_names if name in TOOL_REGISTRY}


def get_tool_definitions_for_persona(persona: str) -> list[dict]:
    """
    Get OpenAI/Gemini-compatible function definitions for a persona's tools.
    These are sent to the cloud model for function-calling.
    """
    tool_names = PERSONA_TOOLS.get(persona, [])
    definitions = []

    for name in tool_names:
        fn = TOOL_REGISTRY.get(name)
        if fn and fn.__doc__:
            definitions.append({
                "name": name,
                "description": fn.__doc__.strip().split("\n")[0],
                "parameters": _infer_params(fn),
            })
    return definitions


def _infer_params(fn) -> dict:
    """Infer parameter schema from function annotations."""
    import inspect
    params = {}
    sig = inspect.signature(fn)
    for pname, param in sig.parameters.items():
        if pname in ("self", "db"):
            continue
        ptype = "string"
        if param.annotation == int:
            ptype = "integer"
        params[pname] = {"type": ptype, "description": f"Parameter: {pname}"}

    return {
        "type": "object",
        "properties": params,
        "required": [
            p for p, v in sig.parameters.items()
            if p not in ("self", "db") and v.default is inspect.Parameter.empty
        ],
    }
