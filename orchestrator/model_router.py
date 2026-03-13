"""
Model Router (§7).
Maps complexity_score to model_hint and groups tasks into waves by model tier.
"""
from typing import Optional


# ═══════════════════════════════════════════════════════
# Complexity → Model Mapping
# ═══════════════════════════════════════════════════════

# Thresholds for model selection based on complexity_score (0-10)
MODEL_THRESHOLDS = {
    "high":   7,   # complexity_score >= 7 → Heavy model (Opus/Pro)
    "medium": 4,   # complexity_score >= 4 → Medium model (Sonnet/Flash Thinking)
    # complexity_score < 4 → Light model (Haiku/Flash)
}

MODEL_TIERS = {
    "high": {
        "label": "🧠 Heavy",
        "examples": ["Gemini Pro", "Claude Opus"],
        "max_context": 32_000,
    },
    "medium": {
        "label": "⚙️ Medium",
        "examples": ["Gemini Flash Thinking", "Claude Sonnet"],
        "max_context": 8_000,
    },
    "low": {
        "label": "💨 Light",
        "examples": ["Gemini Flash", "Claude Haiku"],
        "max_context": 4_000,
    },
}


def score_to_model_hint(complexity_score: int) -> str:
    """
    Convert a complexity_score (0-10) to a model_hint string.

    Score mapping:
      0-3 → "low" (Light)
      4-6 → "medium" (Medium)
      7-10 → "high" (Heavy)
    """
    if complexity_score >= MODEL_THRESHOLDS["high"]:
        return "high"
    elif complexity_score >= MODEL_THRESHOLDS["medium"]:
        return "medium"
    return "low"


def estimate_complexity(
    instruction: str,
    files: Optional[list[str]] = None,
    depends_on: Optional[list[str]] = None,
    persona: str = "coder",
) -> int:
    """
    Heuristic estimation of task complexity (0-10).
    Used by the Planner when the user doesn't provide explicit scores.

    Factors:
      - Instruction length (more detail = more complex)
      - Number of files involved
      - Number of dependencies
      - Persona weight (analysis/design > implementation > tests/docs)
    """
    score = 0

    # Instruction complexity — longer instructions typically mean more complex tasks
    instruction_len = len(instruction)
    if instruction_len > 500:
        score += 3
    elif instruction_len > 200:
        score += 2
    elif instruction_len > 50:
        score += 1

    # Files involved — more files = more complex
    file_count = len(files or [])
    if file_count >= 5:
        score += 3
    elif file_count >= 3:
        score += 2
    elif file_count >= 1:
        score += 1

    # Dependencies — tasks with many dependencies tend to be integration-heavy
    dep_count = len(depends_on or [])
    if dep_count >= 3:
        score += 2
    elif dep_count >= 1:
        score += 1

    # Persona weight — some roles inherently handle more complex tasks
    persona_weight = {
        "coder": 1,       # Base weight
        "reviewer": 1,    # Similar to coder
        "tester": 0,      # Typically simpler (generate tests)
        "documenter": 0,  # Typically simpler (generate docs)
    }
    score += persona_weight.get(persona, 1)

    # Keyword detection for high-complexity patterns
    high_complexity_keywords = [
        "refactor", "redesign", "architect", "migrate",
        "security", "performance", "optimize", "concurrent",
        "transaction", "rollback", "distributed",
    ]
    instruction_lower = instruction.lower()
    keyword_hits = sum(1 for kw in high_complexity_keywords if kw in instruction_lower)
    score += min(keyword_hits, 2)  # Cap keyword bonus at 2

    return min(score, 10)  # Cap at 10


# ═══════════════════════════════════════════════════════
# Wave Grouping
# ═══════════════════════════════════════════════════════


def group_tasks_by_model(db, wave: Optional[int] = None) -> dict[str, list[dict]]:
    """
    Group tasks by their model_hint for wave planning.
    Returns dict: {"high": [tasks...], "medium": [tasks...], "low": [tasks...]}.
    """
    query = "SELECT * FROM tasks"
    params = ()
    if wave is not None:
        query += " WHERE wave = ?"
        params = (wave,)

    tasks = db.execute(query, params).fetchall()

    groups: dict[str, list[dict]] = {"high": [], "medium": [], "low": []}
    for task in tasks:
        hint = task["model_hint"] or "medium"
        groups.setdefault(hint, []).append(dict(task))

    return groups


def format_wave_checkpoint(wave: int, model_hint: str, tasks: list[dict]) -> str:
    """
    Format a human-readable wave checkpoint message.
    Displayed to the user when switching models between waves.
    """
    tier = MODEL_TIERS.get(model_hint, MODEL_TIERS["medium"])
    task_summary = "\n".join(
        f"  • {t['id']}: {t['instruction'][:80]}..." if len(t.get('instruction', '')) > 80
        else f"  • {t['id']}: {t.get('instruction', 'N/A')}"
        for t in tasks
    )
    parallel = " ⚡ PARALELO" if len(tasks) > 1 else ""

    return (
        f"╔{'═' * 58}╗\n"
        f"║  🔄 OLEADA {wave} — Modelo: {tier['label']:<30}     ║\n"
        f"║  Ejemplos: {', '.join(tier['examples']):<46}║\n"
        f"║  Tareas ({len(tasks)}){parallel:<50}║\n"
        f"╚{'═' * 58}╝\n"
        f"{task_summary}\n"
        f"\n👉 Cambia al modelo sugerido y escribe 'continuar'"
    )
