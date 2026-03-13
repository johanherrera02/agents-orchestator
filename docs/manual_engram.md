# 📖 Guía de Uso de Engram (Memoria Persistente)

Engram es la herramienta que utiliza el Orchestrator para guardar decisiones, aprendizajes y estados del proyecto de forma permanente. Tú también puedes consultarla e interactuar con ella directamente desde la terminal de VS Code o Android Studio.

## 🚀 Interfaz Visual (TUI)
La forma más fácil de ver tus memorias es usando la interfaz de terminal interactiva.
**Comando:**
```powershell
.agent\bin\engram.exe tui
```
*Usa las flechas del teclado para navegar y ESC para salir.*

## 🔍 Consultas Rápidas (CLI)
Si prefieres ver información rápida directamente en la terminal:

### Ver contexto reciente
Muestra lo último que se ha trabajado en el proyecto (sesiones anteriores):
```powershell
.agent\bin\engram.exe context
```

### Buscar memorias
Busca por palabras clave en toda la base de datos del proyecto actvo:
```powershell
.agent\bin\engram.exe search "PalabraClave"
```

### Ver estadísticas
Consulta cuánta "memoria" tiene acumulada el agente:
```powershell
.agent\bin\engram.exe stats
```

## 📝 Guardar memorias manualmente
Si quieres registrar algo tú mismo manualmente (un aprendizaje o nota rápida):
```powershell
.agent\bin\engram.exe save "Título" "Tu observación aquí" --project "NombreProyecto" --type "note"
```

## 🔗 Enlaces Oficiales
- **Repositorio GitHub:** [Gentleman-Programming/engram](https://github.com/Gentleman-Programming/engram)
- **Documentación Completa:** [DOCS.md](https://github.com/Gentleman-Programming/engram/blob/main/DOCS.md)
