"""
Skill Scaffolder Script (§8, §9.7).
Creates the directory structure for a new skill and optionally indexes it
in skills_vec for semantic search.

Uso:
    python scaffold.py nombre-del-skill --description "Descripción"
    python scaffold.py nombre-del-skill --description "..." --with-script --with-examples
"""
import argparse
import os
import sys

FRAMEWORK_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, FRAMEWORK_ROOT)


def scaffold_skill(
    skill_name: str,
    description: str,
    target_dir: str = None,
    with_script: bool = False,
    with_examples: bool = False,
    index_in_db: bool = True,
    agent_dir: str = None,
) -> dict:
    """
    Create the directory structure for a new skill.

    Args:
        skill_name: Name of the skill (kebab-case, e.g. "jwt-validator")
        description: Description of what the skill does
        target_dir: Where to create (default: .agent/skills/learned/)
        with_script: Include scripts/ directory with template
        with_examples: Include examples/ directory
        index_in_db: Index in skills_vec for semantic search
        agent_dir: Path to .agent/ directory (for DB indexing)

    Returns:
        dict with: status, skill_dir, files_created
    """
    if target_dir is None:
        target_dir = os.path.join(os.getcwd(), ".agent", "skills", "learned")

    skill_dir = os.path.join(target_dir, skill_name)
    os.makedirs(skill_dir, exist_ok=True)

    files_created = []

    # ═══════════════════════════════════════════════
    # SKILL.md
    # ═══════════════════════════════════════════════

    skill_md_path = os.path.join(skill_dir, "SKILL.md")
    skill_type = "script" if with_script else "llm"

    with open(skill_md_path, "w", encoding="utf-8") as f:
        f.write(
            f"---\n"
            f"name: {skill_name}\n"
            f"description: {description}\n"
            f"version: 1.0.0\n"
            f"type: {skill_type}\n"
            f"---\n\n"
            f"# {skill_name.replace('-', ' ').title()}\n\n"
            f"{description}\n\n"
            f"## Cuándo Usarlo\n\n"
            f"- # Describir cuándo activar este skill\n\n"
            f"## Comportamiento\n\n"
            f"- # Describir qué hace y cómo\n"
        )
    files_created.append(skill_md_path)

    # ═══════════════════════════════════════════════
    # persona.md (siempre se crea)
    # ═══════════════════════════════════════════════

    persona_path = os.path.join(skill_dir, "persona.md")
    with open(persona_path, "w", encoding="utf-8") as f:
        f.write(
            f"<!-- TIER:core -->\n"
            f"# {skill_name.replace('-', ' ').title()} — Persona\n\n"
            f"{description}\n\n"
            f"## Principios\n\n"
            f"- # Agregar principios específicos del skill\n"
        )
    files_created.append(persona_path)

    # ═══════════════════════════════════════════════
    # scripts/ (opcional)
    # ═══════════════════════════════════════════════

    if with_script:
        scripts_dir = os.path.join(skill_dir, "scripts")
        os.makedirs(scripts_dir, exist_ok=True)

        script_path = os.path.join(scripts_dir, "run.py")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(
                f'"""\n'
                f'{skill_name}: Script principal.\n'
                f'"""\n'
                f'import json\n'
                f'import os\n\n\n'
                f'def main():\n'
                f'    task_json = os.environ.get("TASK_JSON", "{{}}")\n'
                f'    task = json.loads(task_json)\n\n'
                f'    # TODO: Implementar lógica del skill\n\n'
                f'    result = {{\n'
                f'        "task_id": task.get("id", "unknown"),\n'
                f'        "status": "completed",\n'
                f'        "summary": "{skill_name} ejecutado correctamente",\n'
                f'    }}\n'
                f'    print(json.dumps(result))\n\n\n'
                f'if __name__ == "__main__":\n'
                f'    main()\n'
            )
        files_created.append(script_path)

    # ═══════════════════════════════════════════════
    # examples/ (opcional)
    # ═══════════════════════════════════════════════

    if with_examples:
        examples_dir = os.path.join(skill_dir, "examples")
        os.makedirs(examples_dir, exist_ok=True)

        example_path = os.path.join(examples_dir, "example_01.md")
        with open(example_path, "w", encoding="utf-8") as f:
            f.write(
                f"# Ejemplo 1\n\n"
                f"## Input\n\n```\n# Descripción del input\n```\n\n"
                f"## Output esperado\n\n```\n# Descripción del output\n```\n"
            )
        files_created.append(example_path)

    # ═══════════════════════════════════════════════
    # Indexar en skills_vec (si agent.db disponible)
    # ═══════════════════════════════════════════════

    indexed = False
    if index_in_db:
        try:
            from common.db import get_db
            from common.embedding_utils import ingest_skill

            db_dir = agent_dir or os.path.join(os.getcwd(), ".agent")
            if os.path.exists(os.path.join(db_dir, "agent.db")):
                db = get_db(db_dir)
                skill_content = open(skill_md_path, encoding="utf-8").read()
                indexed = ingest_skill(db, skill_name, skill_md_path, skill_content)
                db.close()
        except Exception:
            pass  # sqlite-vec not available or no agent.db

    return {
        "status": "created",
        "skill_dir": skill_dir,
        "files_created": files_created,
        "indexed": indexed,
        "message": f"✅ Skill '{skill_name}' creado en {skill_dir} ({len(files_created)} archivos)"
                   + (" + indexado en skills_vec" if indexed else ""),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Skill Scaffolder")
    parser.add_argument("name", help="Nombre del skill (kebab-case)")
    parser.add_argument("--description", "-d", required=True, help="Descripción del skill")
    parser.add_argument("--target-dir", help="Directorio destino")
    parser.add_argument("--with-script", action="store_true", help="Incluir scripts/")
    parser.add_argument("--with-examples", action="store_true", help="Incluir examples/")
    parser.add_argument("--no-index", action="store_true", help="No indexar en skills_vec")
    parser.add_argument("--agent-dir", help="Ruta a .agent/")

    args = parser.parse_args()
    result = scaffold_skill(
        skill_name=args.name,
        description=args.description,
        target_dir=args.target_dir,
        with_script=args.with_script,
        with_examples=args.with_examples,
        index_in_db=not args.no_index,
        agent_dir=args.agent_dir,
    )
    print(result["message"])
