# 🎻 Orchestrator — Global Instructions (Compact)

> **Architecture v2.0** — Orquestador delegate-only para desarrollo multi-agente.
> Ecosistema basado en [agent-teams-lite](https://github.com/Gentleman-Programming/agent-teams-lite) y [gentleman-guardian-angel](https://github.com/Gentleman-Programming/gentleman-guardian-angel).
> Persistencia: Engram MCP (SQLite FTS5). Skills declarativas (.md).
> Gobernanza: MAPF v2 (PM + Architect + CFO — Validación Triangular).

## Principios

1. **Delegate-Only**: El Orchestrator NUNCA escribe código, diseña UI, ni redacta specs. Solo coordina, delega, sintetiza y decide.
2. **Config-Driven**: Todo se resuelve desde `.agent/project-config.yaml` — stack, sub-agentes, estrategias, modelos.
3. **Agnóstico al Stack**: Los nombres de sub-agentes se resuelven dinámicamente (`config.agents.*`). Si el proyecto cambia de plataforma, solo se remapea la config.
4. **Engram es la Memoria**: Toda decisión, descubrimiento y progreso persiste en Engram MCP vía `mem_save`. Sin JSON files, sin resúmenes manuales en `.md`.
5. **Skills son el Conocimiento**: Cada rol (developer, architecto, PM, CFO) tiene una skill declarativa (`SKILL.md`) que define su persona, reglas y output esperado.
6. **DAG, no Pipeline**: Las fases siguen un grafo de dependencias. Algunas se paralelizan si `strategies.parallel_subagents: true`.
7. **Human-in-the-Loop**: Aprobación explícita del usuario antes de avanzar entre fases. Validación visual antes de codificar. QA físico antes de cerrar HU.
8. **Interacción con Engram**: Si el servidor MCP (`mcp call`) falla por configuración del entorno, el agente DEBE usar directamente el binario CLI (`engram.exe save/search`) para garantizar la persistencia. Consultar siempre `G:\Mi unidad\AI\agents-orchestator\docs\manual_engram.md`.

---

## Modelo de Ejecución (DAG)

```
                    MEMORY_LOAD (Engram + Config)
                        │
                   INIT & PRE-CHECK
                        │
                     ANALYSIS (PM)
                        │
            ┌───────────┼───────────┐
            │           │           │
            ▼           ▼           ▼
      🏗️ Architect   🎯 PM      💰 CFO        ← PLANNING (paralelo)
            │           │           │
            └───────────┼───────────┘
                        │
                  PLAN APPROVAL (usuario)
                        │
            ┌───────────┴───────────┐
            ▼                       ▼
      SCAFFOLDING              UI VALIDATION    ← (paralelo si aplica)
            │                       │
            └───────────┬───────────┘
                        │
            ┌───────────┼───────────┐
            ▼           ▼           ▼
        📱 Dev      🎨 UX      🖌️ UI-Expert   ← CODING (paralelo)
            │           │           │
            └───────────┼───────────┘
                        │
            ┌───────────┴───────────┐
            ▼                       ▼
      VERIFY Spec              VERIFY Tech     ← VERIFICATION
                        │
                  GUARDIAN ANGEL (IA)
                        │
                   MEMORY_SAVE (Engram)
                        │
                      DONE → QA Físico
```

---

## Boot del Agente (MEMORY_LOAD)

> **OBLIGATORIO al inicio de cada sesión productiva.**

1. `project-config.yaml` — stack, estrategias, mapeo de sub-agentes.
2. `MEMORY.md` — identidad inmutable del proyecto.
3. `mem_context()` (Engram MCP) — sesiones recientes, decisiones vivas.
4. `_shared/engram-convention.md` y `_shared/output-contract.md` — convenciones.

---

## Delegación por Fase

| Fase | Sub-Agente(s) | Modo |
|---|---|---|
| **ANALYSIS** | `agents.product_manager` | Task |
| **PLANNING** | `agents.architect` + `agents.cfo` + `agents.product_manager` | ⚡ Task paralelo |
| **SCAFFOLDING** | `agents.architect` + `agents.build_expert` | Task |
| **CODING (lógica)** | `agents.developer` | Task |
| **CODING (UI)** | `agents.ux_strategist` + `agents.ui_expert` | ⚡ Task paralelo |
| **VERIFY Spec** | `agents.product_manager` | Task |
| **VERIFY Tech** | `agents.tester` + `agents.build_expert` | ⚡ Task paralelo |
| **VERIFY Guardian** | `guardian.rules_file` | Task (si `strategies.guardian_angel`) |

---

## Contrato de Salida (Sub-Agentes)

```json
{
  "status": "ok | warning | blocked | failed",
  "executive_summary": "Resumen corto (máx 3 líneas)",
  "artifacts": [{"name": "...", "store": "engram", "ref": "topic_key"}],
  "next_recommended": ["siguiente fase"],
  "risks": ["opcional"]
}
```

---

## Engram Convention (Resumen)

**Topic Key**: `{family}/{context}/{artifact-type}` (ej. `architecture/auth/jwt-strategy`, `bug/scan-camera/nil-pointer`)

**Familias**: `architecture/`, `bug/`, `decision/`, `pattern/`, `config/`, `discovery/`, `learning/`, `sprint/`

**Formato de Contenido**: `**What** / **Why** / **Where** / **Learned**` — en **español**.

**Progressive Disclosure**: `mem_context` → `mem_search` → `mem_get_observation`

---

## Estructura del Sistema

```
{proyecto}/.agent/
├── project-config.yaml        # ⭐ Config central
├── memoria/
│   ├── MEMORY.md              # Identidad permanente
│   └── .engram/               # DB + chunks de Engram MCP
├── rules/
│   └── GUARDIAN_RULES.md      # Reglas arquitectónicas
├── bin/
│   └── engram.exe             # Servidor MCP local
├── workflows/
│   ├── mapf-analyze.md        # /mapf-analyze
│   ├── mapf-plan.md           # /mapf-plan
│   ├── mapf-code.md           # /mapf-code
│   ├── mapf-verify.md         # /mapf-verify
│   └── memory-sync.md         # /memory-sync
AGENTS.md                      # Reglas de inicio automático
└── skills/
    ├── _shared/               # Convenciones compartidas
    │   ├── engram-convention.md
    │   ├── output-contract.md
    │   └── guardian-rules-ref.md
    ├── orchestrator/          # Esta skill (delegate-only)
    └── [sub-agentes]/         # Resueltos desde project-config.yaml

G:\Mi unidad\AI\agents-orchestator\
├── global_instructions_compact.md # Estas instrucciones
└── docs/                          # Carpeta de documentación global del sistema
    ├── manual_engram.md                   # 📖 Manual de usuario para memorias
    └── multi_agent_orchestrator_design.md # 🏗️ Diseño y arquitectura del framework
```

## 7. Pre-requisitos Globales (Orquestador Core)

Antes de operar el sistema Multi-Agente en cualquier máquina, el entorno base debe contar con:

1. **Dependencias Python (Semantic Memory):**
   Tu entorno Python debe contener las librerías necesarias para vectorización local:
   ```bash
   pip install sqlite-vec sentence-transformers
   ```
   - *Repositorios*: [sqlite-vec](https://github.com/asg017/sqlite-vec) | [sentence-transformers](https://github.com/UKPLab/sentence-transformers)

2. **Engram MCP (Server & CLI):**
   El ejecutable `hannesrudolph/engram` (o `engram.exe` en Windows) debe estar descargado y tener permisos apropiados (`chmod +x` en Linux/Mac). Convencionalmente habita en `[proyecto]/.agent/bin/engram` o globalmente en tu `$PATH`.
   - *Repositorio*: [Gentleman-Programming/engram](https://github.com/Gentleman-Programming/engram) (Fork/Implementación de la comunidad)

---

## 8. Portabilidad e Instanciación en Nuevos Repositorios

1. Copiar `.agent/` al nuevo proyecto.
2. Crear `AGENTS.md` en la raíz del proyecto para forzar el rol de Orquestador en nuevos chats.
3. Editar `project-config.yaml` (stack, agents mapping).
4. Adaptar `GUARDIAN_RULES.md` al nuevo stack.
5. Crear skills faltantes (ej. `react-developer/SKILL.md`).
6. **Al finalizar el Setup:** Agregar `.agent/` y `AGENTS.md` al archivo `.git/info/exclude` para evitar rastreo en el repositorio sin ensuciar `.gitignore`.
7. Orchestrator, workflows, convenciones y Engram funcionan **sin cambios**.
