"""
Layered Security — Permissions by Persona (§10.6).
Strict role-based access control for read/write/execute operations.
Dry-run confirmation for destructive operations outside src/.
"""
import os
from pathlib import Path
from typing import Optional


# ═══════════════════════════════════════════════════════
# Permission Definitions
# ═══════════════════════════════════════════════════════

# Actions: read, write, execute, delete
PERSONA_PERMISSIONS = {
    "coder": {
        "read": True,
        "write": True,
        "execute": False,  # Cannot run arbitrary commands
        "delete": False,   # Cannot delete files
        "allowed_write_patterns": [
            "src/**", "lib/**", "app/**", "pkg/**",
            "*.py", "*.java", "*.js", "*.ts", "*.go", "*.rs",
            "*.html", "*.css", "*.scss",
        ],
        "denied_write_patterns": [
            ".env", "*.secret", "*.key", "*.pem",
            "docker-compose*.yml", "Dockerfile",
            ".github/**", ".gitlab-ci.yml",
            "agent.db",
        ],
    },
    "tester": {
        "read": True,
        "write": True,
        "execute": True,   # Can run test commands
        "delete": False,
        "allowed_write_patterns": [
            "test/**", "tests/**", "spec/**", "__tests__/**",
            "*_test.*", "test_*.*", "*Test.*", "*Spec.*",
        ],
        "denied_write_patterns": [
            "src/**",  # Tester should NOT modify source code
            ".env", "*.secret",
            "agent.db",
        ],
        "allowed_execute_patterns": [
            "pytest*", "npm test*", "mvn test*", "gradle test*",
            "jest*", "go test*", "cargo test*",
        ],
    },
    "reviewer": {
        "read": True,
        "write": False,    # READ ONLY — reviewers don't modify code
        "execute": False,
        "delete": False,
        "allowed_write_patterns": [],
        "denied_write_patterns": ["**"],  # Everything denied
    },
    "documenter": {
        "read": True,
        "write": True,
        "execute": False,
        "delete": False,
        "allowed_write_patterns": [
            "docs/**", "README.md", "CHANGELOG.md",
            "*.md", "*.rst", "*.txt",
            "**/*.md",
        ],
        "denied_write_patterns": [
            "src/**", "test/**", "tests/**",
            ".env", "*.secret",
            "agent.db",
        ],
    },
    "evaluator": {
        "read": True,
        "write": False,    # READ ONLY — evaluators validate, not modify
        "execute": False,
        "delete": False,
        "allowed_write_patterns": [],
        "denied_write_patterns": ["**"],
    },
    "product-manager": {
        "read": True,
        "write": True,
        "execute": False,
        "delete": False,
        "allowed_write_patterns": [
            "docs/**", "features/**", "*.md",
        ],
        "denied_write_patterns": [
            "src/**", "test/**", "tests/**", "agent.db",
        ],
    },
    "solution-architect": {
        "read": True,
        "write": True,
        "execute": False,
        "delete": False,
        "allowed_write_patterns": [
            "docs/**", "architecture/**", "adrs/**", "*.md",
        ],
        "denied_write_patterns": [
            "src/**", "agent.db",
        ],
    },
    "cfo-tecnico": {
        "read": True,
        "write": True,
        "execute": False,
        "delete": False,
        "allowed_write_patterns": [
            "docs/**", "finance/**", "*.md",
        ],
        "denied_write_patterns": [
            "src/**", "test/**", "agent.db",
        ],
    },
    "ux-engineer": {
        "read": True,
        "write": True,
        "execute": False,
        "delete": False,
        "allowed_write_patterns": [
            "docs/**", "design/**", "src/main/res/**", "*.md",
        ],
        "denied_write_patterns": [
            "agent.db",
        ],
    },
    "android-developer": {
        "read": True,
        "write": True,
        "execute": False,
        "delete": False,
        "allowed_write_patterns": [
            "src/**", "build.gradle*", "app/**", "*.kt", "*.xml",
        ],
        "denied_write_patterns": [
            "agent.db", ".env", "*.secret",
        ],
    },
}


# ═══════════════════════════════════════════════════════
# Validation Functions
# ═══════════════════════════════════════════════════════


def validate_action(
    persona: str,
    action: str,
    target_path: Optional[str] = None,
    command: Optional[str] = None,
) -> tuple[bool, str]:
    """
    Validate if a persona is allowed to perform an action.

    Args:
        persona: Worker persona name
        action: "read" | "write" | "execute" | "delete"
        target_path: File path for read/write/delete actions
        command: Command string for execute actions

    Returns:
        (is_allowed, reason)
    """
    permissions = PERSONA_PERMISSIONS.get(persona)
    if permissions is None:
        return False, f"Persona '{persona}' no reconocida"

    # Check base action permission
    if not permissions.get(action, False):
        return False, f"Persona '{persona}' no tiene permiso de '{action}'"

    # For write actions, check path patterns
    if action == "write" and target_path:
        return _validate_write_path(persona, target_path, permissions)

    # For execute actions, check command patterns
    if action == "execute" and command:
        return _validate_execute_command(persona, command, permissions)

    # For delete, always deny (no persona has delete permission)
    if action == "delete":
        return False, f"Eliminación de archivos no permitida para '{persona}'"

    return True, "Acción permitida"


def requires_confirmation(
    persona: str,
    action: str,
    target_path: Optional[str] = None,
    project_root: str = ".",
) -> bool:
    """
    Determine if an action requires dry-run confirmation.
    Returns True for destructive operations outside src/.

    Per §10.6: Mandatory confirmation for:
      - Any write outside of src/ directory
      - Any execute action
      - Any file that matches denied patterns
    """
    if action == "execute":
        return True

    if action == "delete":
        return True

    if action == "write" and target_path:
        abs_target = os.path.abspath(target_path)
        abs_src = os.path.abspath(os.path.join(project_root, "src"))

        # Writes outside src/ require confirmation
        if not abs_target.startswith(abs_src):
            return True

        # Writes to config/infrastructure files always require confirmation
        config_patterns = [
            ".env", "docker", "dockerfile", "makefile",
            ".github", ".gitlab", "ci", "cd",
            "package.json", "pom.xml", "build.gradle",
            "requirements.txt", "pyproject.toml",
        ]
        basename = os.path.basename(target_path).lower()
        if any(p in basename for p in config_patterns):
            return True

    return False


# ═══════════════════════════════════════════════════════
# Internal Helpers
# ═══════════════════════════════════════════════════════


def _validate_write_path(
    persona: str, target_path: str, permissions: dict
) -> tuple[bool, str]:
    """Validate write permission against allowed/denied patterns."""
    target = Path(target_path)

    # Check denied patterns first (deny takes precedence)
    for pattern in permissions.get("denied_write_patterns", []):
        if target.match(pattern):
            return False, f"Escritura denegada: '{target_path}' coincide con patrón prohibido '{pattern}'"

    # Check allowed patterns
    allowed = permissions.get("allowed_write_patterns", [])
    if not allowed:
        return False, f"Persona '{persona}' no tiene patrones de escritura permitidos"

    for pattern in allowed:
        if target.match(pattern):
            return True, f"Escritura permitida: coincide con '{pattern}'"

    return False, (
        f"Persona '{persona}' no puede escribir en '{target_path}'. "
        f"Patrones permitidos: {', '.join(allowed[:3])}..."
    )


def _validate_execute_command(
    persona: str, command: str, permissions: dict
) -> tuple[bool, str]:
    """Validate execute permission against allowed command patterns."""
    allowed = permissions.get("allowed_execute_patterns", [])
    if not allowed:
        return False, f"Persona '{persona}' no tiene comandos permitidos"

    cmd_lower = command.lower().strip()
    for pattern in allowed:
        # Simple prefix match (pattern without *)
        prefix = pattern.rstrip("*").lower()
        if cmd_lower.startswith(prefix):
            return True, f"Comando permitido: coincide con '{pattern}'"

    return False, (
        f"Comando no permitido para '{persona}': '{command[:50]}'. "
        f"Permitidos: {', '.join(allowed[:3])}"
    )
