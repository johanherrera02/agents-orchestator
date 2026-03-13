import os
import sys
import json
import uuid
from pathlib import Path

# Configurar PYTHONPATH para encontrar el framework y las librerías locales
framework_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, framework_root)

from orchestrator.planner import Planner
from orchestrator.wave_engine import WaveEngine, format_wave_report

def main():
    agent_dir = r"c:\repositorios\movil\foxvyapp\.agent"

    print("=== Iniciando Misión de Prueba del Orchestrator v3.0 ===")
    
    # 1. Instanciar Planner
    planner = Planner(project_root=r"c:\repositorios\movil\foxvyapp", agent_dir=agent_dir)
    
    # 2. Definir Tareas de la Misión con IDs únicos
    mission_id = str(uuid.uuid4())[:8]
    tasks = [
        {
            "id": f"T-PM-{mission_id}",
            "persona": "product-manager",
            "instruction": "Extrae el North Star Metric de la historia de usuario Onboarding Tendero.",
            "wave": 1,
            "complexity_score": 3,
            "files": [r"g:\Mi unidad\Proyectos\Foxvy\historias\EP10_HU002_onboarding_tendero.md"]
        },
        {
            "id": f"T-ARCH-{mission_id}",
            "persona": "solution-architect",
            "instruction": "Define los Architectural Drivers para el Onboarding Tendero asumiendo captura de fotos offline.",
            "wave": 1,
            "complexity_score": 4,
            "depends_on": [] # En paralelo con el PM
        }
    ]
    
    # 3. Planificar Misión
    print("Planificando misión...")
    plan_result = planner.plan_mission(tasks)
    print(json.dumps(plan_result, indent=2))
    
    if plan_result["status"] == "error":
        print("Error en planificación. Abortando.")
        return

    print("\n--- DB STATE AFTER PLAN_MISSION ---")
    import sqlite3
    db = sqlite3.connect(r"c:\repositorios\movil\foxvyapp\.agent\agent.db")
    db.row_factory = sqlite3.Row
    for r in db.execute("SELECT id, status, wave FROM tasks"):
        print(dict(r))
    print("-----------------------------------\n")

    # 4. Ejecutar Oleadas (WaveEngine)
    engine = WaveEngine(project_root=r"c:\repositorios\movil\foxvyapp", agent_dir=agent_dir, max_workers=2)
    
    while True:
        next_wave = planner.get_next_wave()
        if not next_wave:
            print("Misión completada. No hay más oleadas.")
            break
            
        wave_num = next_wave["wave"]
        print(f"\nGenerando session_summary para oleada {wave_num}...")
        planner.update_session_summary(wave_num)
        
        print(f"Iniciando ejecución de Oleada {wave_num} (Model Hint: {next_wave['model_hint']})...")
        wave_result = engine.run_wave(wave_num)
        
        print("\n" + format_wave_report(wave_result))

    # 5. Estado final
    print("\nEstado Final de la Misión:")
    print(json.dumps(planner.get_mission_status(), indent=2))

if __name__ == "__main__":
    main()
