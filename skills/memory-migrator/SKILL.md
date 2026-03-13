---
name: memory-migrator
description: Herramienta de migración estructural para mover el conocimiento de formato texto (MD) al agent.db utilizando embeddings semánticos y sqlite-vec.
type: script
---

# Migrador de Memorias (Markdown a Semántica)

> **Propósito**: Absorber la memoria legada del framework MAPF (archivos `MEMORY.md`, 
> `decisions_log.md`, `learnings.md`) hacia la memoria semántica (`agent.db`) del Orchestrator.

## Uso del Skill

Este skill ejecuta un script Python que lee los archivos Markdown, los divide 
en chunks semánticos lógicos, invoca el modelo local de sentence-transformers y 
guarda los embeddings en `context_vec`.

**Comando:**
```bash
python ~/.agents-orchestrator/skills/memory-migrator/scripts/migrate_foxvy.py --agent-dir <RUTA_DEL_PROYECTO>
```
