"""Legacy modernization planner: an inventory of modules in, a step-by-step migration plan out.

The ordering and classification are plain code, so the same input always gives the same plan.
AI is used only for the short narrative at the top, and a template covers the case with no model.
"""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, Field

from .llm import ask_json

MAX_MODULES = 2000  # larger inventories should be split by subsystem


class Thresholds(BaseModel):
    """The rules of thumb, as data. Tune them to your system instead of editing code."""

    wrap_fan_in: int = Field(4, ge=1)     # this many dependents: put an API in front before touching it
    extract_fan_in: int = Field(2, ge=0)  # at most this many dependents: safe to carve out
    busy: int = Field(6, ge=1)            # changes per year that make a module worth moving early


class Module(BaseModel):
    name: str = Field(min_length=1)
    depends_on: list[str] = Field(default_factory=list)
    changes_per_year: int = Field(0, ge=0)
    has_tests: bool = False
    ui_bound: bool = False  # logic tangled into screens


class Narrative(BaseModel):
    summary: str


class State(TypedDict, total=False):
    modules: list[dict[str, Any]]
    errors: list[str]
    fan_in: dict[str, int]
    units: list[list[str]]       # groups that must move together (cycles)
    actions: dict[str, str]
    waves: list[list[str]]
    summary: str
    report: str


def load(state: State) -> dict[str, Any]:
    """Check the inventory before using it. Bad input stops here, with a clear message."""
    raw = state["modules"]
    if len(raw) > MAX_MODULES:
        return {"modules": [], "errors": [f"{len(raw)} modules is over the limit of {MAX_MODULES}; split by subsystem"]}
    errors: list[str] = []
    mods: list[Module] = []
    for i, item in enumerate(raw):
        try:
            mods.append(Module(**item))
        except (TypeError, ValueError) as exc:
            errors.append(f"entry {i + 1} is not a valid module: {str(exc).splitlines()[0]}")
    names: set[str] = set()
    for m in mods:
        if m.name in names:
            errors.append(f"duplicate module name: {m.name}")
        names.add(m.name)
    for m in mods:
        errors += [f"{m.name} depends on unknown module {d}" for d in m.depends_on if d not in names]
    return {"modules": [m.model_dump() for m in mods], "errors": errors}


def after_load(state: State) -> str:
    return "stop" if state["errors"] else "analyse"


def sccs(graph: dict[str, list[str]]) -> list[list[str]]:
    """Tarjan's algorithm, written without recursion so a 2000-module chain cannot overflow the stack.

    Modules that depend on each other in a loop come back together as one unit.
    """
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    out: list[list[str]] = []
    counter = 0
    for root in sorted(graph):
        if root in index:
            continue
        work: list[tuple[str, int]] = [(root, 0)]
        while work:
            v, i = work.pop()
            if i == 0:
                index[v] = low[v] = counter
                counter += 1
                stack.append(v)
                on_stack.add(v)
            descended = False
            deps = graph[v]
            for j in range(i, len(deps)):
                w = deps[j]
                if w not in index:
                    work.append((v, j + 1))  # come back to v after w is finished
                    work.append((w, 0))
                    descended = True
                    break
                if w in on_stack:
                    low[v] = min(low[v], index[w])
            if descended:
                continue
            if low[v] == index[v]:
                comp: list[str] = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                out.append(sorted(comp))
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
    return sorted(out)


def analyse(state: State) -> dict[str, Any]:
    graph = {m["name"]: m["depends_on"] for m in state["modules"]}
    fan_in = dict.fromkeys(graph, 0)
    for deps in graph.values():
        for d in set(deps):
            fan_in[d] += 1
    return {"fan_in": fan_in, "units": sccs(graph)}


def make_classify(t: Thresholds) -> Any:
    def classify(state: State) -> dict[str, Any]:
        actions = {}
        for m in state["modules"]:
            fan_in = state["fan_in"][m["name"]]
            if fan_in >= t.wrap_fan_in:
                actions[m["name"]] = "wrap with an API first"
            elif m["changes_per_year"] >= t.busy and fan_in <= t.extract_fan_in:
                actions[m["name"]] = "extract early"
            elif m["changes_per_year"] == 0 and fan_in == 0:
                actions[m["name"]] = "retire if unused"
            else:
                actions[m["name"]] = "leave for now"
        return {"actions": actions}
    return classify


def plan(state: State) -> dict[str, Any]:
    """Waves: a module moves only after everything it depends on has moved or been wrapped."""
    units = state["units"]
    unit_of = {n: i for i, u in enumerate(units) for n in u}
    needs: dict[int, set[int]] = {i: set() for i in range(len(units))}
    dependents: dict[int, set[int]] = {i: set() for i in range(len(units))}
    for m in state["modules"]:
        for d in m["depends_on"]:
            a, b = unit_of[m["name"]], unit_of[d]
            if a != b:
                needs[a].add(b)
                dependents[b].add(a)
    level = dict.fromkeys(needs, 0)
    pending = {i: len(n) for i, n in needs.items()}
    ready = sorted(i for i, n in pending.items() if n == 0)
    while ready:  # Kahn's algorithm: a unit is placed once everything it needs is placed
        i = ready.pop()
        for k in dependents[i]:
            level[k] = max(level[k], level[i] + 1)
            pending[k] -= 1
            if pending[k] == 0:
                ready.append(k)
    waves: dict[int, list[str]] = {}
    for i, unit in enumerate(units):
        waves.setdefault(level[i], []).extend(unit)
    return {"waves": [sorted(waves[k]) for k in sorted(waves)]}


def narrate(state: State) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for a in state["actions"].values():
        counts[a] = counts.get(a, 0) + 1
    loops = [u for u in state["units"] if len(u) > 1]
    fallback = Narrative(summary=(
        f"{len(state['actions'])} modules in {len(state['waves'])} waves. "
        + ", ".join(f"{n} to {a}" for a, n in sorted(counts.items())) + ". "
        + (f"{len(loops)} circular group(s) must move together." if loops else "No circular dependencies.")
    ))
    result = ask_json(
        "Write a two-sentence plain-language summary of this migration plan for a non-technical sponsor. "
        'Use only the facts given. Return {"summary": "..."}.',
        fallback.summary, Narrative, fallback,
    )
    return {"summary": result.summary}


STYLE = {
    "wrap with an API first": "fill:#fde68a,stroke:#b45309",
    "extract early": "fill:#bbf7d0,stroke:#15803d",
    "retire if unused": "fill:#e5e7eb,stroke:#6b7280",
    "leave for now": "fill:#fff,stroke:#6b7280",
}


def mermaid(state: State) -> str:
    """A dependency diagram you can paste into any Markdown viewer that supports Mermaid."""
    ids = {m["name"]: f"n{i}" for i, m in enumerate(state["modules"])}
    lines = ["flowchart LR"]
    for m in state["modules"]:
        lines.append(f'  {ids[m["name"]]}["{m["name"]}"]')
    for m in state["modules"]:
        lines += [f"  {ids[m['name']]} --> {ids[d]}" for d in m["depends_on"]]
    for m in state["modules"]:
        lines.append(f"  style {ids[m['name']]} {STYLE[state['actions'][m['name']]]}")
    return "\n".join(lines)


def render(state: State) -> dict[str, Any]:
    mods = {m["name"]: m for m in state["modules"]}
    lines = ["# Migration plan", "", state["summary"], ""]
    for n, wave in enumerate(state["waves"], 1):
        lines += [f"## Wave {n}", ""]
        for name in wave:
            m = mods[name]
            flags = [f"{state['fan_in'][name]} dependents", f"{m['changes_per_year']} changes/yr"]
            if not m["has_tests"]:
                flags.append("no tests: add tests first")
            if m["ui_bound"]:
                flags.append("logic mixed into screens")
            lines.append(f"- **{name}**: {state['actions'][name]} ({'; '.join(flags)})")
        lines.append("")
    loops = [u for u in state["units"] if len(u) > 1]
    if loops:
        lines += ["## Circular dependencies (move together)", "", *(f"- {', '.join(u)}" for u in loops), ""]
    lines += ["## Dependency map", "", "```mermaid", mermaid(state), "```", ""]
    return {"report": "\n".join(lines)}


def reject(state: State) -> dict[str, Any]:
    return {"report": "# Inventory has problems\n\n" + "\n".join(f"- {e}" for e in state["errors"])}


def build_graph(thresholds: Thresholds | None = None) -> CompiledStateGraph[Any, Any, Any, Any]:
    g = StateGraph(State)
    for name, fn in [("load", load), ("analyse", analyse), ("classify", make_classify(thresholds or Thresholds())),
                     ("plan", plan), ("narrate", narrate), ("render", render), ("reject", reject)]:
        g.add_node(name, fn)
    g.add_edge(START, "load")
    g.add_conditional_edges("load", after_load, {"analyse": "analyse", "stop": "reject"})
    g.add_edge("analyse", "classify")
    g.add_edge("classify", "plan")
    g.add_edge("plan", "narrate")
    g.add_edge("narrate", "render")
    g.add_edge("render", END)
    g.add_edge("reject", END)
    return g.compile()
