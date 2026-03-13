---
name: agent-setup
description: Inicializa un proyecto con la estructura .agent/ y agent.db
version: 1.0.0
type: script
---

# Agent Setup — Bootstrapping de Proyecto

Genera la estructura `.agent/` completa en un proyecto nuevo, incluyendo
`agent.db` con el schema completo inicializado.

## Cuándo Usarlo
- Al configurar un proyecto por primera vez con el orquestador
- Cuando se necesita reinicializar la base de datos de un proyecto

## Pre-requisitos Globales (Orquestador)

Antes de inicializar cualquier proyecto, el entorno global del sistema debe tener las herramientas instaladas:

1. **Python 3.10+**: Requerido para ejecutar el framework y los scripts de configuración.
2. **Dependencias de Memoria (Semantic Search)**:
   ```bash
   pip install sqlite-vec sentence-transformers
   ```
   *(Consultar: [sqlite-vec github](https://github.com/asg017/sqlite-vec) y [sentence-transformers github](https://github.com/UKPLab/sentence-transformers))*
3. **Motor Engram**: El binario compilado de Engram (`engram` o `engram.exe`) debe estar descargado y tener permisos de ejecución (`chmod +x`), ubicado convencionalmente en `.agent/bin/` del proyecto o globalmente configurado.
   *(Consultar: [engram github](https://github.com/Gentleman-Programming/engram))*

## Qué Genera

```
{proyecto}/
└── .agent/
    ├── instructions.md        ← Referencia al framework
    ├── project_context.md     ← Template para configurar el proyecto
    ├── agent.db               ← BD inicializada con schema completo
    ├── personas/              ← Copia de personas del framework (para overrides)
    ├── memory/
    │   └── session_summary.md ← Vacío, listo para la primera oleada
    └── skills/
        └── learned/           ← Directorio para skills auto-aprendidos
```

## Uso

```bash
# 1. Asegurar dependencias de memoria semántica (solo una vez por entorno global)
pip install sqlite-vec sentence-transformers

# 2. Inicializar el proyecto local
python ~/.agents-orchestrator/skills/agent-setup/scripts/setup.py /ruta/al/proyecto
```

O desde el orquestador:
```
/skills run agent-setup --project /ruta/al/proyecto
```
