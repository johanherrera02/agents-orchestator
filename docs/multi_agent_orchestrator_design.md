# 🏗️ Diseño del Sistema Orquestador Multi-Agente — v2.0 (MAPF & MCP)

> **Naturaleza del Sistema**: Orquestador **Delegate-Only** para desarrollo de software guiado por IA.  
> El Orquestador nunca escribe código de producción, no diseña UI ni redacta especificaciones directamente. Su única función es **coordinar, enrutar, delegar, sintetizar resultados y decidir el avance** en un flujo de trabajo (Grafo Acíclico Dirigido - DAG) determinista.
> 
> **Persistencia Estructural**: Delegada por completo a **Engram MCP** (SQLite FTS5 + Vectores opcionales locales).  
> **Gobernanza**: Multi-Agent Product Framework (**MAPF v2**) — Validación triangular temprana (Product Manager + Architect + CFO Técnico).

---

## 1. Principios Core de la Arquitectura

1. **Patrón "Router / Delegate-Only"**: El nodo central (Orchestrator) opera como un director de orquesta. Recibe un prompt del usuario, evalúa el estado del proyecto, e invoca *Tools* (Herramientas de LLM) especializadas que representan a otros agentes (ej. `call:developer`, `call:pm`). El Orquestador no compila ni sube archivos, delega.
2. **Config-Driven (Desacoplamiento del Stack)**: Todo el comportamiento del sistema, la carga de agentes y la habilitación de reglas, reside en el archivo estático `.agent/project-config.yaml`. Esto aísla la lógica del framework de la infraestructura objetivo. Si el proyecto pasa de React a Angular, solo se reasignan las `skills_banks` en la configuración.
3. **Engram como Única Fuente de Verdad (SSOT)**: El problema clásico de los agentes radica en un contexto inflado (archivos JSON, PDFs cacheados, summaries interminables). Aquí, el agente utiliza **Engram**, un servidor local MCP que conecta a una base de datos SQLite FTS5 (Full-Text Search). Cada decisión, descubrimiento o hito, persiste ahí. El agente recupera esta información *bajo demanda*, reduciendo dramáticamente el uso de tokens.
4. **Skills Declarativas e Inyectables**: El "cerebro", tono y restricciones de cada sub-agente reside en una carpeta que contiene un `SKILL.md`. Al invocar un agente, el sistema inyecta esta skill como la "System Prompt" del agente hijo. No hay código de enrutamiento hardcodeado: las habilidades son módulos de comportamiento desconectables.
5. **Human-in-the-Loop Estricto (Checkpoints)**: El flujo de trabajo no es una "caja negra" que ejecuta de principio a fin. El diseño impone *Checkpoints* donde el sistema se detiene explícitamente y transfiere el control al humano (aprobación de un Plan de Arquitectura, validación visual en un emulador, confirmación de QA físico).

---

## 2. Diagrama Estructural del Sistema (DAG de MAPF v2)

El ciclo de vida de una Historia de Usuario (HU) o Épica atraviesa el siguiente **Grafo Acíclico Dirigido**. Esta topología garantiza dependencias, ejecución paralela donde sea posible, y barreras de control de calidad.

```mermaid
graph TD
    %% Nodos Principales
    BOOT[BOOT SEQUENCE: Context + Engram]
    INIT[ANALYSIS: Product Manager]
    
    BOOT --> INIT

    %% Fase Planning
    subgraph PLANNING_PHASE
        P_ARCH[Architect: System Design]
        P_CFO[CFO: FinOps]
        P_PM[PM: Spec Check]
        
        P_ARCH --> PLAN_SYNC((Sync Central))
        P_CFO --> PLAN_SYNC
        P_PM --> PLAN_SYNC
    end
    
    INIT --> PLANNING_PHASE
    PLAN_SYNC --> H_APPROVAL{USER APPROVAL}
    
    %% Fase Execution
    subgraph EXECUTION_PHASE
        E_SCAFFOLD[Scaffolding: Arch + Build Exp]
        E_UI_VAL{UI Validation}
        
        E_DEV[Developer: Logic & Code]
        E_UX[UX/UI Expert: Visuals]
        
        E_SCAFFOLD --> E_DEV
        E_UI_VAL --> E_UX
        
        E_DEV --> EXEC_SYNC((Sync Central))
        E_UX --> EXEC_SYNC
    end
    
    H_APPROVAL -->|"Approved"| E_SCAFFOLD
    H_APPROVAL -->|"Approved"| E_UI_VAL
    
    %% Fase Verification
    subgraph VERIFICATION_PHASE
        V_SPEC[Verify Spec: PM]
        V_TECH[Verify Tech: Tester]
        
        V_SPEC --> V_SYNC((Sync Central))
        V_TECH --> V_SYNC
        
        V_SYNC --> GA[Guardian Angel: Rules]
    end
    
    EXEC_SYNC --> VERIFICATION_PHASE
    
    %% Output / End
    GA --> SAVE[MEMORY SAVE: Engram MCP]
    
    subgraph DEPLOY_PHASE
       QA{QA FISICO}
       DONE((DONE))
       QA -->|"Success"| DONE
    end
    
    SAVE --> QA
```

---

## 3. Desglose de Fases (El Ciclo MAPF)

### 3.1. Phase: Analysis & Planning (La Validación Triangular)
En la ingeniería de prompt clásica, un LLM actúa como programador de inmediato. En MAPF v2 (Multi-Agent Product Framework), la fase de planificación exige el acuerdo de 3 roles antes de tocar código:
- **Architect**: Traduce la visión a drivers arquitectónicos, define modelos de datos, inyección de dependencias y rutas.
- **PM (Product Manager)**: Asegura que la arquitectura no ha mutado (scope creep) la Historia de Usuario original y define la taxonomía de la feature.
- **CFO Técnico**: Agent evalúa si la solución elegida (ej. Firebase vs Room, S3 vs LocalStorage) es escalable desde un punto de vista de costos base de nube.

**Objetivo:** Producir un `implementation_plan.md` unificado. Aquí ocurre el **primer Checkpoint humano**.

### 3.2. Phase: Scaffolding & Execution (El Patrón Paralelo)
Una vez el humano aprueba el plan, el Orchestrator delega el trabajo al entorno de desarrollo:
1. Las tareas de **Base/Scaffolding** (creación de módulos, dependencias Gradle/NPM) ocurren primero.
2. Si hay impacto visual, se envía un plan de UI al humano para **Validación Visual Intermedia**.
3. Se lanzan agentes en paralelo (ej. *UX Engineer* en UI, *Developer* en capas de Data/Domain). Cada sub-agente posee un `SKILL.md` con conocimiento experto (ej. "usar StateFlow en lugar de LiveData" o "seguir los principios Fitts' Law en la interfaz").

**Objetivo:** Una feature compilable, pero aún no testeada por calidad.

### 3.3. Phase: Verification & Guardian
Antes de fusionar código o marcar un ticket en Jira como completado, el Orchestrator forza un filtro de salida:
- **PM / Tester**: Verifica los Spec Compliance. Si la regla decía "el botón debe ser azul", el Tester o el PM revisa el código de UI para comprobar los atributos hexadecimales de Compose o CSS. Si falla localmente, solicita rectificación al `Developer`.
- **Guardian Angel**: Una rutina del sistema que toma las guías locales del proyecto ubicadas en `.agent/rules/GUARDIAN_RULES.md` y busca infracciones de anti-patrones en el PR/Commit resultante. *(Ref: [Gentleman-Programming/gentleman-guardian-angel](https://github.com/Gentleman-Programming/gentleman-guardian-angel))*

**Objetivo:** Producir software resiliente a regresiones y deuda técnica temprana.

---

## 4. Gestión de la Información (Engram y Sistema de Archivos Local)

El éxito y resiliencia del orquestador descentralizado radica en la persistencia estática inmersa directamente en el repositorio local. La unidad central es la carpeta oculta `.agent/`.

### Topología Local

```text
{mi_proyecto}/
├── .agent/
│   ├── project-config.yaml        # ⭐ Configuración (Lenguajes, Sub-Agentes, Feature Flags)
│   ├── memoria/
│   │   ├── MEMORY.md              # Documento textual de identidad del producto (Visión, target)
│   │   └── .engram/               # Base de datos SQLite gestionada por Engram MCP
│   ├── rules/
│   │   └── GUARDIAN_RULES.md      # Reglas arquitectónicas estrictas de linting estático humano/IA
│   ├── bin/
│   │   └── engram.exe             # Ejecutable auto-contenido (Local MCP Server)
│   ├── workflows/
│   │   ├── mapf-analyze.md        # Workflows documentados (Macros lanzables vía slash commands)
│   │   ├── mapf-plan.md
│   │   └── mapf-code.md
│   └── skills/
│       ├── _shared/               # Convenciones YAML/Markdown compartidas
│       ├── orchestrator/          # La habilidad delegada al propio orquestador
│       ├── android-developer/     # Agent Skill aislada que define a un Dev Android (prompts, rules)
│       ├── product-manager/       # Agent Skill 
│       ├── ux-engineer/           # Agent Skill 
│       └── [y otras inyectables...]
├── src/                           # Código de tu aplicación...
```

### Funcionamiento de Engram MCP (Model Context Protocol)

Engram no es un LLM, sino una capa de recuperación rápida de contexto:
- **Progressive Disclosure**: El agente lee `context` para ver los últimos logros superficiales (`offset = 3`). Si un desarrollador necesita saber porqué eligieron "Room Database" hace 2 meses, el Orchestrator emite `Search("Room Database")` a Engram. Se recupera solo la decisión precisa (una entrada de 3 líneas), en lugar de enviar toneladas de archivos Markdown al modelo LMM.
- **Protocolo de Inserción**: Al terminar un DAG, el Orchestrator emite `mcp call mem_save` (ej. `EP10_HU001: Offline-first architecture in place`). 
- **Offline + Fallback**: Al utilizar SQLite WAL, dos agentes / interfaces pueden consultar al mismo tiempo. Si por restricciones del entorno, el servidor MCP no puede iniciar o es bloqueado, existe una regla inmutable impuesta: **el Orchestrator usará llamadas a terminal directa** usando `bin\engram.exe save "Context"` sin depender del protocolo externo.

---

## 5. El Contrato de Delegación JSON

Las comunicaciones entre la "mente" del Orchestrator y los sub-agentes asignados no es coloquial, es de formato estructurado (`structured generation`). 
Cualquier sub-agente llamado para el trabajo debe finalizar su invocación entregando el siguiente payload en los logs o a través del stream. Esto dictamina si el nodo en el Grafo (DAG) puede ser superado hacia la siguiente fase:

```json
{
  "status": "ok | warning | blocked | failed",
  "executive_summary": "He actualizado la capa de dominio añadiendo `UserType` como StateFlow en lugar del antiguo modelo de Firestore.",
  "artifacts": [
    {
      "name": "diagrama_arquitectura.md",
      "store": "engram",
      "ref": "architecture/domain/user-model-upgrade"
    }
  ],
  "next_recommended": ["VERIFICATION: Technical Test pass needed"],
  "risks": ["El uso directo del compilador presenta delays, recomiendo cachear."]
}
```

* **status**: `blocked` forzará al Orchestrator a emitir un *Notify User* deteniendo el proceso completo y solicitando acción manual en el código o aclaración.
* **artifacts**: Mapea los archivos que no vivirán en la cháchara efímera, y ordena persistirlos con `mem_save`.

---

## 6. Portabilidad e Instanciación en Nuevos Repositorios

El sistema carece de servicios SaaS externos caros. Para orquestar un nuevo repositorio de software (por un ejemplo, un backend en Golang o un portal en React), la operación toma minutos y es local:

1. **Clonado**: Se copia la carpeta plantilla `.agent/` a la raíz del nuevo repositorio.
2. **Configuración Inmutable**: En `project-config.yaml` se altera el parámetro del stack (ej. `language: golang`). Se declaran qué "agentes" en `skills/` van a estar activos.
3. **Memoria Blanca**: La carpeta `memoria/.engram/` estará vacía y lista para iniciar su primer registro en la sesión fundacional.
4. **Ejecución**: Se inicia cualquier IDE con IA de capacidades MCP (Antigravity, Cline, VSCode Claude). El Agente, guiado por su instrucción global, leerá por impulso la carpeta `.agent/` y transformará su identidad. Todo operará sin cambiar el código central del LLM.

---
> **Manual de Integridad**: Para instrucciones y uso directo manual sobre la matriz de Engram y el historial de agentes del proyecto, consultar la ruta del explorador de archivos maestro: `docs/manual_engram.md`.
