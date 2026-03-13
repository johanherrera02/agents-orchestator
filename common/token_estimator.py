"""
Token estimator for cost budgeting (§2.4).
Estimates tokens per task and total mission cost.
"""


# Rough approximation: 1 token ≈ 4 characters (English/code)
# For Spanish text: 1 token ≈ 3.5 characters
CHARS_PER_TOKEN = 4

# Pricing per million tokens (input) — approximate, update as needed
MODEL_PRICING = {
    "high": {
        "examples": ["claude-opus", "gemini-pro", "gpt-4o"],
        "input_per_million": 15.00,
        "output_per_million": 75.00,
    },
    "medium": {
        "examples": ["claude-sonnet", "gemini-flash-thinking", "gpt-4o-mini"],
        "input_per_million": 3.00,
        "output_per_million": 15.00,
    },
    "low": {
        "examples": ["claude-haiku", "gemini-flash", "gpt-4o-mini"],
        "input_per_million": 0.25,
        "output_per_million": 1.25,
    },
}


def estimate_tokens(text: str) -> int:
    """Estimate token count from text length."""
    return max(1, len(text) // CHARS_PER_TOKEN)


def estimate_task_tokens(task: dict) -> int:
    """
    Estimate total tokens for a task based on its components:
    - System prompt (~300 tokens)
    - Task instruction
    - Files to process (estimated)
    - Expected output (~200 tokens)
    """
    base_prompt = 300  # System prompt + persona
    instruction = estimate_tokens(task.get("instruction", ""))
    
    # Estimate file tokens: ~500 tokens per file on average
    file_count = len(task.get("files", []))
    file_tokens = file_count * 500
    
    output_estimate = 200  # Worker result JSON
    
    return base_prompt + instruction + file_tokens + output_estimate


def estimate_mission_cost(tasks: list[dict]) -> dict:
    """
    Estimate total tokens and cost for an entire mission.
    Returns breakdown by model tier.
    """
    breakdown = {"high": 0, "medium": 0, "low": 0}
    
    for task in tasks:
        hint = task.get("model_hint", "medium")
        tokens = estimate_task_tokens(task)
        breakdown[hint] = breakdown.get(hint, 0) + tokens

    total_tokens = sum(breakdown.values())
    total_cost = 0.0
    
    cost_detail = {}
    for tier, tokens in breakdown.items():
        if tokens > 0:
            pricing = MODEL_PRICING.get(tier, MODEL_PRICING["medium"])
            input_cost = (tokens / 1_000_000) * pricing["input_per_million"]
            output_cost = (tokens / 1_000_000) * pricing["output_per_million"]
            tier_cost = input_cost + output_cost
            total_cost += tier_cost
            cost_detail[tier] = {
                "tokens": tokens,
                "cost_usd": round(tier_cost, 6),
            }

    return {
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost, 6),
        "breakdown": cost_detail,
    }


def format_budget_report(cost_data: dict) -> str:
    """Format a human-readable budget report."""
    lines = [
        f"💰 Presupuesto estimado de la misión:",
        f"   Total tokens: {cost_data['total_tokens']:,}",
        f"   Costo estimado: ${cost_data['total_cost_usd']:.4f} USD",
        "",
    ]
    for tier, detail in cost_data.get("breakdown", {}).items():
        icon = "🧠" if tier == "high" else "⚙️" if tier == "medium" else "💨"
        lines.append(
            f"   {icon} {tier}: {detail['tokens']:,} tokens (${detail['cost_usd']:.4f})"
        )
    return "\n".join(lines)
