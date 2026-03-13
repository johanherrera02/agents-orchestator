---
name: skill-scaffolder
description: Crea la estructura de un nuevo skill y lo indexa en skills_vec
version: 1.0.0
type: script
---

# Skill Scaffolder — Creador de Skills

Genera la estructura de carpetas y archivos para un nuevo skill,
y opcionalmente lo indexa en `skills_vec` de `agent.db` para búsqueda semántica.

## Cuándo Usarlo
- Al crear un skill nuevo con `/skills create mi-skill`
- Cuando el Evaluator aprende un nuevo patrón y necesita persistirlo

## Qué Genera

```
skills/{nombre}/
├── SKILL.md       # Metadatos + instrucciones
├── persona.md     # Prompt del Worker (opcional)
├── scripts/       # Rutinas Python determinísticas (opcional)
└── examples/      # Few-shot examples (opcional)
```

## Uso

```bash
python scaffold.py mi-skill --description "Validación de JWT en Spring Boot"
python scaffold.py mi-skill --description "..." --with-script --with-examples
```
