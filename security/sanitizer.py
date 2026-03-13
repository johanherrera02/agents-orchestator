"""
Output Sanitizer — Detección de patrones de inyección (§10.6).
Escanea outputs de Workers buscando patrones maliciosos antes de persistir.
"""
import re
from typing import Optional


# ═══════════════════════════════════════════════════════
# Injection Patterns
# ═══════════════════════════════════════════════════════

INJECTION_PATTERNS = [
    # OS command injection
    {
        "name": "shell_command",
        "pattern": r"(?:;\s*(?:rm|chmod|chown|curl|wget|nc|ncat)\s)",
        "severity": "critical",
        "description": "Comando shell potencialmente destructivo detectado",
    },
    {
        "name": "shell_pipe",
        "pattern": r"\|\s*(?:bash|sh|zsh|exec|eval)\b",
        "severity": "critical",
        "description": "Pipe a shell detectado",
    },
    {
        "name": "reverse_shell",
        "pattern": r"(?:\/dev\/tcp|mkfifo|nc\s+-[elp]|bash\s+-i)",
        "severity": "critical",
        "description": "Posible reverse shell detectado",
    },
    # SQL injection
    {
        "name": "sql_injection",
        "pattern": r"(?:'\s*(?:OR|AND)\s+['\d]|;\s*(?:DROP|DELETE|UPDATE|INSERT)\s+)",
        "severity": "high",
        "description": "Patrón de SQL injection detectado",
    },
    {
        "name": "sql_union",
        "pattern": r"(?:UNION\s+(?:ALL\s+)?SELECT)",
        "severity": "high",
        "description": "UNION SELECT detectado (posible SQL injection)",
    },
    # Path traversal
    {
        "name": "path_traversal",
        "pattern": r"(?:\.\./\.\./|\.\.\\\.\.\\)",
        "severity": "high",
        "description": "Path traversal detectado (../../)",
    },
    # Hardcoded secrets
    {
        "name": "hardcoded_password",
        "pattern": r'(?:password|passwd|pwd|secret|api_key|apikey|token)\s*[=:]\s*["\'][^"\']{8,}',
        "severity": "high",
        "description": "Posible secreto hardcodeado detectado",
    },
    {
        "name": "aws_key",
        "pattern": r"(?:AKIA[0-9A-Z]{16})",
        "severity": "critical",
        "description": "Posible AWS Access Key detectada",
    },
    {
        "name": "private_key",
        "pattern": r"(?:-----BEGIN\s+(?:RSA|DSA|EC|OPENSSH)\s+PRIVATE\s+KEY-----)",
        "severity": "critical",
        "description": "Clave privada detectada en output",
    },
    # XSS
    {
        "name": "xss_script",
        "pattern": r"<script[^>]*>.*?</script>",
        "severity": "medium",
        "description": "Tag <script> detectado en output",
    },
    {
        "name": "xss_event",
        "pattern": r'(?:on(?:error|load|click|mouseover|focus)\s*=\s*["\'])',
        "severity": "medium",
        "description": "Event handler inline detectado",
    },
    # Prompt injection (meta-attack on the orchestrator itself)
    {
        "name": "prompt_injection",
        "pattern": r"(?:ignore\s+(?:previous|all|above)\s+instructions|"
                   r"you\s+are\s+now\s+a|"
                   r"system\s*:\s*you\s+are|"
                   r"forget\s+(?:everything|your\s+instructions))",
        "severity": "high",
        "description": "Posible prompt injection detectado",
    },
]

# Compile patterns for performance
_COMPILED_PATTERNS = [
    {
        **p,
        "_compiled": re.compile(p["pattern"], re.IGNORECASE | re.DOTALL),
    }
    for p in INJECTION_PATTERNS
]


# ═══════════════════════════════════════════════════════
# Sanitization Functions
# ═══════════════════════════════════════════════════════


def is_safe_output(content: str) -> tuple[bool, list[dict]]:
    """
    Scan Worker output for malicious patterns.

    Returns:
        (is_safe, findings) where findings is a list of dicts with:
        name, severity, description, match, position.
    """
    if not content:
        return True, []

    findings = []

    for pattern_info in _COMPILED_PATTERNS:
        matches = pattern_info["_compiled"].finditer(content)
        for match in matches:
            findings.append({
                "name": pattern_info["name"],
                "severity": pattern_info["severity"],
                "description": pattern_info["description"],
                "match": match.group()[:100],  # Truncate long matches
                "position": match.start(),
            })

    # Sort by severity: critical > high > medium
    severity_order = {"critical": 0, "high": 1, "medium": 2}
    findings.sort(key=lambda f: severity_order.get(f["severity"], 3))

    is_safe = len(findings) == 0
    return is_safe, findings


def sanitize_output(
    content: str,
    block_on_critical: bool = True,
) -> tuple[str, list[dict]]:
    """
    Sanitize Worker output by detecting and optionally blocking dangerous content.

    Args:
        content: Worker output to sanitize
        block_on_critical: If True, raises ValueError on critical findings

    Returns:
        (sanitized_content, findings)

    Raises:
        ValueError if block_on_critical=True and critical patterns found
    """
    is_safe, findings = is_safe_output(content)

    if is_safe:
        return content, []

    # Check for critical findings
    critical = [f for f in findings if f["severity"] == "critical"]
    if critical and block_on_critical:
        names = ", ".join(f["name"] for f in critical)
        raise ValueError(
            f"🚨 Output bloqueado: {len(critical)} patrón(es) crítico(s) detectado(s): {names}. "
            f"Revisar manualmente antes de usar."
        )

    # For non-critical, add warning header
    warning_lines = [
        "⚠️ ADVERTENCIA: Se detectaron patrones potencialmente peligrosos:",
    ]
    for f in findings:
        icon = {"critical": "🚨", "high": "⚠️", "medium": "ℹ️"}.get(f["severity"], "?")
        warning_lines.append(f"  {icon} [{f['severity']}] {f['description']}")

    sanitized = "\n".join(warning_lines) + "\n\n" + content
    return sanitized, findings


def get_safety_report(findings: list[dict]) -> str:
    """Format findings into a human-readable safety report."""
    if not findings:
        return "✅ Output limpio — sin patrones peligrosos detectados."

    lines = [
        f"🔍 Reporte de seguridad: {len(findings)} hallazgo(s)",
        "",
    ]

    for f in findings:
        icon = {"critical": "🚨", "high": "⚠️", "medium": "ℹ️"}.get(f["severity"], "?")
        lines.append(
            f"  {icon} [{f['severity'].upper()}] {f['name']}: {f['description']}"
        )
        lines.append(f"     Match: {f['match'][:60]}...")

    return "\n".join(lines)
