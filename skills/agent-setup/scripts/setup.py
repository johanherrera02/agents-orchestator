"""
Agent Setup Script — Bootstrapping de proyecto (§9.6).
Genera la estructura .agent/ completa con agent.db inicializado.

Uso:
    python setup.py /ruta/al/proyecto
    python setup.py .                    # Proyecto actual
"""
import argparse
import os
import shutil
import sys

# Add framework root to path
FRAMEWORK_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, FRAMEWORK_ROOT)

from common.db import get_db, init_schema, init_vec_tables


def setup_project(project_root: str, force: bool = False) -> dict:
    """
    Initialize .agent/ directory for a project.

    Args:
        project_root: Path to the project root
        force: If True, overwrite existing .agent/ directory

    Returns:
        dict with: status, files_created, agent_dir
    """
    project_root = os.path.abspath(project_root)
    agent_dir = os.path.join(project_root, ".agent")

    if os.path.exists(agent_dir) and not force:
        return {
            "status": "skipped",
            "message": f".agent/ ya existe en {project_root}. Usa --force para reinicializar.",
            "agent_dir": agent_dir,
        }

    files_created = []

    # ═══════════════════════════════════════════════
    # Crear estructura de directorios
    # ═══════════════════════════════════════════════

    dirs = [
        agent_dir,
        os.path.join(agent_dir, "personas"),
        os.path.join(agent_dir, "memory"),
        os.path.join(agent_dir, "skills", "learned"),
    ]
    for d in dirs:
        os.makedirs(d, exist_ok=True)

    # ═══════════════════════════════════════════════
    # instructions.md — Referencia al framework
    # ═══════════════════════════════════════════════

    instructions_path = os.path.join(agent_dir, "instructions.md")
    if not os.path.exists(instructions_path) or force:
        with open(instructions_path, "w", encoding="utf-8") as f:
            f.write(
                "# Instrucciones del Proyecto\n\n"
                "> Este proyecto usa el framework `.agents-orchestrator`.\n"
                f"> Framework: {FRAMEWORK_ROOT}\n\n"
                "## Inicio Rápido\n\n"
                "```bash\n"
                "# Ejecutar una misión completa\n"
                "/orchestrate ISSUE-123\n\n"
                "# Listar skills disponibles\n"
                "/skills list\n\n"
                "# Ejecutar un skill específico\n"
                "/skills run compliance-checker\n"
                "```\n\n"
                "## Configuración\n\n"
                "Edita `project_context.md` para configurar el stack, convenciones y skills del proyecto.\n"
            )
        files_created.append(instructions_path)

    # ═══════════════════════════════════════════════
    # project_context.md — Template de configuración
    # ═══════════════════════════════════════════════

    context_path = os.path.join(agent_dir, "project_context.md")
    if not os.path.exists(context_path) or force:
        with open(context_path, "w", encoding="utf-8") as f:
            f.write(
                "# Contexto del Proyecto\n\n"
                "## Runtime\n"
                "language: \n"
                "framework: \n"
                "architecture: \n\n"
                "## Embeddings\n"
                "embedding_model: paraphrase-multilingual-MiniLM-L12-v2\n\n"
                "## Skills Banks (rutas absolutas o relativas, en orden de prioridad)\n"
                "skills_banks:\n"
                "  # - ../../shared-skills/\n"
                "  # - ~/my-org/common-skills/\n\n"
                "## Conventions\n"
                "- # Agregar convenciones del proyecto aquí\n\n"
                "## Skills\n"
                "enabled: []\n"
                "disabled: []\n"
            )
        files_created.append(context_path)

    # ═══════════════════════════════════════════════
    # session_summary.md — Vacío
    # ═══════════════════════════════════════════════

    summary_path = os.path.join(agent_dir, "memory", "session_summary.md")
    if not os.path.exists(summary_path) or force:
        with open(summary_path, "w", encoding="utf-8") as f:
            f.write("# Session Summary\n\nNo hay misiones activas.\n")
        files_created.append(summary_path)

    # ═══════════════════════════════════════════════
    # Copiar personas del framework (para overrides)
    # ═══════════════════════════════════════════════

    framework_personas = os.path.join(FRAMEWORK_ROOT, "personas")
    if os.path.isdir(framework_personas):
        project_personas = os.path.join(agent_dir, "personas")
        for persona_file in os.listdir(framework_personas):
            if persona_file.endswith(".md"):
                src = os.path.join(framework_personas, persona_file)
                dst = os.path.join(project_personas, persona_file)
                if not os.path.exists(dst) or force:
                    shutil.copy2(src, dst)
                    files_created.append(dst)

    # ═══════════════════════════════════════════════
    # agent.db — Inicializar con schema completo
    # ═══════════════════════════════════════════════

    db = get_db(agent_dir)
    init_schema(db)
    vec_ok = init_vec_tables(db)

    # Guardar estado de inicialización
    with db:
        db.execute("""
            INSERT OR REPLACE INTO mission_state (key, value)
            VALUES ('initialized', 'true')
        """)
        db.execute("""
            INSERT OR REPLACE INTO mission_state (key, value)
            VALUES ('vec_enabled', ?)
        """, (str(vec_ok).lower(),))

    db.close()
    files_created.append(os.path.join(agent_dir, "agent.db"))

    return {
        "status": "created",
        "agent_dir": agent_dir,
        "files_created": files_created,
        "vec_enabled": vec_ok,
        "message": f"✅ Proyecto inicializado en {agent_dir} ({len(files_created)} archivos)",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Agent Setup — Bootstrapping de proyecto")
    parser.add_argument("project", nargs="?", default=".", help="Ruta al proyecto")
    parser.add_argument("--force", action="store_true", help="Reinicializar si ya existe")

    args = parser.parse_args()
    result = setup_project(args.project, force=args.force)

    print(result["message"])
    if result["status"] == "created":
        print(f"   📁 {result['agent_dir']}")
        print(f"   📊 sqlite-vec: {'✅ habilitado' if result.get('vec_enabled') else '⚠️ no disponible'}")
        for f in result.get("files_created", []):
            print(f"   + {os.path.relpath(f, result['agent_dir'])}")
