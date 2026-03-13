"""
DAG Validator (§10.5).
Detects cycles in the task dependency graph before execution starts.
If a cycle is detected, the mission is aborted with a descriptive error.
"""
from typing import Optional


def has_cycle(db) -> bool:
    """
    Check if the DAG in dag_edges contains any cycles.
    Uses DFS with an in-stack set for O(V+E) detection.

    Returns True if a cycle exists.
    """
    edges = db.execute("SELECT task_id, depends_on_id FROM dag_edges").fetchall()

    # Build adjacency list
    graph: dict[str, list[str]] = {}
    for edge in edges:
        graph.setdefault(edge["task_id"], []).append(edge["depends_on_id"])

    visited: set[str] = set()
    in_stack: set[str] = set()

    def dfs(node: str) -> bool:
        visited.add(node)
        in_stack.add(node)
        for dep in graph.get(node, []):
            if dep in in_stack:
                return True  # Back-edge → cycle
            if dep not in visited and dfs(dep):
                return True
        in_stack.discard(node)
        return False

    return any(dfs(n) for n in graph if n not in visited)


def find_cycle(db) -> Optional[list[str]]:
    """
    Find and return the actual cycle path if one exists.
    Returns list of task IDs forming the cycle, or None.
    Useful for error messages.
    """
    edges = db.execute("SELECT task_id, depends_on_id FROM dag_edges").fetchall()

    graph: dict[str, list[str]] = {}
    for edge in edges:
        graph.setdefault(edge["task_id"], []).append(edge["depends_on_id"])

    visited: set[str] = set()
    in_stack: set[str] = set()
    path: list[str] = []

    def dfs(node: str) -> Optional[list[str]]:
        visited.add(node)
        in_stack.add(node)
        path.append(node)

        for dep in graph.get(node, []):
            if dep in in_stack:
                # Found cycle — extract the cycle portion
                cycle_start = path.index(dep)
                return path[cycle_start:] + [dep]
            if dep not in visited:
                result = dfs(dep)
                if result:
                    return result

        path.pop()
        in_stack.discard(node)
        return None

    for node in graph:
        if node not in visited:
            result = dfs(node)
            if result:
                return result
    return None


def validate_dag(db) -> tuple[bool, str]:
    """
    Validate the DAG is acyclic. Returns (is_valid, message).
    Call this after building the Task Board, before executing any wave.
    """
    cycle = find_cycle(db)
    if cycle:
        cycle_str = " → ".join(cycle)
        return False, f"❌ Ciclo detectado en DAG: {cycle_str}. Misión abortada."
    return True, "✅ DAG válido, sin ciclos."


def get_execution_order(db, wave: int) -> list[list[str]]:
    """
    Get topological execution order for a wave, grouped by parallelizable layers.
    Returns list of lists — each inner list can run in parallel.

    Example: [[T1], [T2, T3], [T4]] means:
      - T1 runs first
      - T2 and T3 run in parallel after T1
      - T4 runs after T2 and T3
    """
    # Get all tasks in this wave
    tasks = db.execute(
        "SELECT id FROM tasks WHERE wave = ?", (wave,)
    ).fetchall()
    task_ids = {r["id"] for r in tasks}

    # Get edges within this wave
    edges = db.execute("""
        SELECT e.task_id, e.depends_on_id
        FROM dag_edges e
        WHERE e.task_id IN ({})
    """.format(",".join("?" * len(task_ids))), list(task_ids)).fetchall()

    # Build in-degree map
    in_degree: dict[str, int] = {tid: 0 for tid in task_ids}
    deps: dict[str, list[str]] = {tid: [] for tid in task_ids}
    for edge in edges:
        if edge["depends_on_id"] in task_ids:
            in_degree[edge["task_id"]] = in_degree.get(edge["task_id"], 0) + 1
            deps[edge["task_id"]].append(edge["depends_on_id"])

    # Kahn's algorithm — layered topological sort
    layers: list[list[str]] = []
    current = [tid for tid, deg in in_degree.items() if deg == 0]

    while current:
        layers.append(sorted(current))  # Sort for determinism
        next_layer = []
        for tid in current:
            # Find tasks that depend on tid
            for edge in edges:
                if edge["depends_on_id"] == tid:
                    in_degree[edge["task_id"]] -= 1
                    if in_degree[edge["task_id"]] == 0:
                        next_layer.append(edge["task_id"])
        current = next_layer

    return layers
