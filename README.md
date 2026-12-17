# Legacy modernization planner

[![ci](https://github.com/NDapsIQ-Systems/legacy-modernization-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/NDapsIQ-Systems/legacy-modernization-planner/actions/workflows/ci.yml) [![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

> "Rewrite it all" is a plan the way "win the lottery" is a retirement plan.

## The scenario
A twenty-year-old desktop application, a dozen tangled modules, and a sponsor asking *"where do we even start?"*. This tool takes a simple inventory (what each module depends on, how often it changes, whether it has tests) and returns a **step-by-step migration plan** built on the strangler-fig idea: wrap the old core, peel off the busy and easy parts first, retire what nobody uses.

It is deliberately **not AI-driven**. Ordering and classification are exact algorithms, so the same inventory gives the same plan every time and you can defend each line. AI is allowed one job: the plain-language summary at the top, with a template used when no model is present.

```
## Wave 1
- db_access: wrap with an API first (6 dependents; no tests: add tests first)
- fax_gateway: retire if unused (0 dependents; 0 changes/yr)
## Wave 2
- pricing: extract early (1 dependents; 9 changes/yr)
...
## Circular dependencies (move together)
- jobs, scheduler
```
The report also includes a colour-coded Mermaid dependency map that GitHub renders in place.

```mermaid
flowchart LR
  L[check inventory] -->|errors| Z[reject with reasons]
  L --> A[count dependents, find loops] --> C[classify] --> P[order into waves] --> N[summary] --> R[plan and map]
```

## Run it
```
pip install -e ".[dev]"
legacy-planner data/dispatch_console.json
legacy-planner data/dispatch_console.json --format json --wrap-fan-in 6 --busy 4
pytest
```
The sample (`data/dispatch_console.json`) is an invented dispatch application.

## Engineering notes
- **Property-based tests.** For 60 random inventories per run, tests assert every module appears exactly once, no module is scheduled before what it depends on, and the answer never changes.
- **Loops handled correctly.** Modules that depend on each other are found with Tarjan's algorithm and moved together as one unit.
- **No recursion limits.** Both graph algorithms are iterative; a test runs a 1,500-module chain.
- **Rules are data.** Thresholds are a validated model, set by flags, not edits to code.
- **Bad input is explained.** Duplicate names, unknown dependencies, invalid entries and oversized files are reported by name.

## Limits
Thresholds are starting values. Real plans also weigh business value, team capacity and risk appetite, which only your people know.

## Stands alone, part of a set
This repository is complete on its own: its own tests, container, CI and licence. It is one of five NDapsIQ AI examples, all built on the same principle: *certainty where it counts, AI where it helps*.

- [Requirements review](https://github.com/NDapsIQ-Systems/requirements-review)
- [Guarded actions](https://github.com/NDapsIQ-Systems/guarded-actions)
- [API design reviewer](https://github.com/NDapsIQ-Systems/api-design-reviewer)
- [Fault triage](https://github.com/NDapsIQ-Systems/fault-triage)

Services and contact: [ndapsiq.com](https://www.ndapsiq.com)
