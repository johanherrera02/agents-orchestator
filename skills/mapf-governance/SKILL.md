---
name: mapf-governance
description: Gobernanza MAPF (Multi-Agent Product Framework). Valida que toda misión pase por PM + CFO + Architect antes de ejecutar código. Implementa Kill Switch y Phase Gate Review.
type: llm
---

# MAPF Governance — Pre-Hook de Validación

> **Propósito**: Garantizar que toda misión de desarrollo pase por la validación
> cruzada de Product Manager, CFO Técnico y Solution Architect antes de generar código.

## Principio Fundamental

Ningún Worker de tipo `coder` puede ejecutar una tarea clasificada como
`complexity_score >= 5` sin que exista un registro de aprobación MAPF en `agent.db`.

## Flujo de Validación

```
1. Planner recibe misión del usuario
2. Planner crea tareas de análisis (wave 1):
   - TASK: PM valida impacto en North Star (persona: product-manager)
   - TASK: CFO valida viabilidad económica (persona: cfo-tecnico)
   - TASK: Architect valida factibilidad técnica (persona: solution-architect)
3. Si los 3 aprueban → Wave 2 (implementación) se desbloquea
4. Si alguno veta → Planner notifica al usuario con el motivo del veto
```

## Criterios de Veto Automático (Kill Switch)

| Agente | Condición de Veto | Acción |
|--------|-------------------|--------|
| **PM** | Feature no impacta North Star Metric | Descartado del backlog |
| **CFO** | Cost/Request proyectado > 15% del ARPU | Bloqueado hasta rediseño |
| **Architect** | Complejidad técnica rompe timeline del MVP | Diferido a fase posterior |

## Excepciones

- Tareas con `complexity_score < 5` (bugfixes, refactors) NO requieren validación MAPF
- El flag `--skip-governance` permite bypass manual (con confirmación del usuario)
