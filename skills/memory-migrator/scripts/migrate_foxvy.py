import os
import sys
import argparse
from pathlib import Path

# Add global orchestrator framework to sys path
script_dir = os.path.dirname(os.path.abspath(__file__))
framework_root = os.path.abspath(os.path.join(script_dir, "../../.."))
sys.path.insert(0, framework_root)
try:
    from common.db import get_db, init_schema, init_vec_tables
    from common.embedding_utils import _get_model, _serialize
except ImportError:
    print("Error: El framework agents-orchestrator no se encontró en el PYTHONPATH.")
    print("Por favor, asegúrese de ejecutar esto desde un entorno con acceso a common.")
    sys.exit(1)


def chunk_text(text: str, max_chunk_size: int = 450) -> list[str]:
    """Divide text into tokens (rough approximation by words) for embedding"""
    words = text.split()
    chunks = []
    current_chunk = []
    
    for word in words:
        current_chunk.append(word)
        if len(current_chunk) >= max_chunk_size:
            chunks.append(" ".join(current_chunk))
            current_chunk = []
            
    if current_chunk:
        chunks.append(" ".join(current_chunk))
        
    return chunks


def migrate_markdown_memory(db, agent_dir: str):
    """Lee MEMORY.md, decisions_log.md, learnings.md y los indexa."""
    files_to_migrate = ["MEMORY.md", "decisions_log.md", "learnings.md"]
    total_chunks = 0
    model = _get_model()
    
    for filename in files_to_migrate:
        # Los archivos suelen estar en el root o en .agent o .agent/memory
        possible_paths = [
            Path(agent_dir) / filename,
            Path(agent_dir).parent / filename,
            Path(agent_dir) / "memoria" / filename
        ]
        
        file_path = None
        for p in possible_paths:
            if p.exists():
                file_path = p
                break
                
        if not file_path:
            print(f"⚠️ {filename} no encontrado, omitiendo.")
            continue
            
        print(f"Migrando {file_path}...")
        content = file_path.read_text(encoding="utf-8")
        chunks = chunk_text(content)
        
        for idx, chunk in enumerate(chunks):
            embedding = model.encode(chunk).tolist()
            
            # Insert meta
            db.execute("""
                INSERT INTO context_meta(content, source)
                VALUES (?, ?)
            """, (f"[{filename} - chunk {idx}]\n{chunk}", "mission_history"))
            
            row = db.execute("SELECT id FROM context_meta ORDER BY id DESC LIMIT 1").fetchone()
            
            # Insert vec
            db.execute("""
                INSERT INTO context_vec(id, embedding)
                VALUES (?, vec_f32(?))
            """, (row["id"], _serialize(embedding)))
            
            total_chunks += 1
            
    print(f"✅ Memoria plana migrada: {total_chunks} chunks indexados en context_vec.")


def migrate_local_skills(db, agent_dir: str):
    """Indexa todas las skills del proyecto local a skills_vec."""
    skills_dir = Path(agent_dir) / "skills"
    if not skills_dir.exists():
        print("⚠️ Carpeta de skills local no encontrada.")
        return
        
    total_skills = 0
    model = _get_model()
    
    for skill_path in skills_dir.rglob("SKILL.md"):
        content = skill_path.read_text(encoding="utf-8")
        embedding = model.encode(content).tolist()
        skill_id = skill_path.parent.name
        
        db.execute("""
            INSERT OR REPLACE INTO skills_meta(skill_id, path, content)
            VALUES (?, ?, ?)
        """, (skill_id, str(skill_path), content))
        
        row = db.execute("SELECT id FROM skills_meta WHERE skill_id = ?", (skill_id,)).fetchone()
        
        db.execute("""
            INSERT OR REPLACE INTO skills_vec(id, embedding)
            VALUES (?, vec_f32(?))
        """, (row["id"], _serialize(embedding)))
        
        total_skills += 1
        
    print(f"✅ Skills locales migradas: {total_skills} indexadas en skills_vec.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-dir", required=True, help="Ruta a /.agent/ de Foxvy")
    parser.add_argument("--dry-run", action="store_true", help="Solo valida archivos")
    args = parser.parse_args()
    
    agent_dir = os.path.abspath(args.agent_dir)
    print(f"Iniciando herramienta de migración en: {agent_dir}")
    
    if args.dry_run:
        print("DRY RUN activado. No se escribirá en la BD.")
        return
        
    db = get_db(agent_dir)
    init_schema(db)
    init_vec_tables(db)
    
    with db:
        migrate_markdown_memory(db, agent_dir)
        migrate_local_skills(db, agent_dir)
        
    print("🎉 Migración completada con éxito.")


if __name__ == "__main__":
    main()
