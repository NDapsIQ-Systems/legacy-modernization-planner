import json
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from legacy_planner.graph import MAX_MODULES, Thresholds, build_graph, sccs

SAMPLE = json.loads((Path(__file__).parents[1] / "data" / "dispatch_console.json").read_text(encoding="utf-8"))


def run(mods=SAMPLE, thresholds=None):
    return build_graph(thresholds).invoke({"modules": mods})


def wave_of(out):
    return {n: i for i, w in enumerate(out["waves"]) for n in w}


def test_heavily_used_module_is_wrapped_not_extracted():
    assert run()["actions"]["db_access"] == "wrap with an API first"


def test_busy_low_coupling_module_is_extracted_early():
    assert run()["actions"]["pricing"] == "extract early"


def test_unused_and_unchanged_module_is_flagged_for_retirement():
    assert run()["actions"]["fax_gateway"] == "retire if unused"


def test_circular_modules_move_together_in_one_wave():
    out = run()
    assert wave_of(out)["scheduler"] == wave_of(out)["jobs"]
    assert ["jobs", "scheduler"] in out["units"]


def test_nothing_moves_before_what_it_depends_on():
    out = run()
    w = wave_of(out)
    for m in out["modules"]:
        for d in m["depends_on"]:
            assert w[d] <= w[m["name"]]


def test_same_input_gives_same_plan():
    assert run()["report"] == run()["report"]


def test_thresholds_change_the_plan():
    relaxed = run(thresholds=Thresholds(wrap_fan_in=10))
    assert relaxed["actions"]["db_access"] != "wrap with an API first"


def test_report_contains_a_dependency_diagram_with_every_module():
    report = run()["report"]
    assert "```mermaid" in report
    assert all(f'"{m["name"]}"' in report for m in SAMPLE)


def test_bad_inventory_is_rejected_with_reasons():
    bad = [
        {"name": "a", "depends_on": ["ghost"]}, {"name": "a"}, {"nombre": "x"},
        {"name": "b", "changes_per_year": -3},
    ]
    report = run(bad)["report"]
    assert "ghost" in report and "duplicate" in report
    assert "entry 3" in report and "entry 4" in report


def test_oversized_inventory_is_rejected():
    big = [{"name": f"m{i}"} for i in range(MAX_MODULES + 1)]
    assert "over the limit" in run(big)["report"]


def test_a_very_long_chain_does_not_blow_the_stack():
    n = 1500
    chain = [{"name": f"m{i}", "depends_on": [f"m{i + 1}"] if i < n - 1 else []} for i in range(n)]
    out = run(chain)
    assert len(out["waves"]) == n


def test_sccs_finds_loops_and_singletons():
    assert sccs({"a": ["b"], "b": ["a"], "c": ["a"]}) == [["a", "b"], ["c"]]


@st.composite
def inventories(draw):
    n = draw(st.integers(min_value=1, max_value=12))
    names = [f"m{i}" for i in range(n)]
    return [
        {"name": name,
         "depends_on": draw(st.lists(st.sampled_from(names), max_size=4, unique=True)),
         "changes_per_year": draw(st.integers(0, 20)),
         "has_tests": draw(st.booleans()), "ui_bound": draw(st.booleans())}
        for name in names
    ]


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(inventories())
def test_for_any_inventory_the_plan_is_complete_ordered_and_stable(mods):
    out = run(mods)
    placed = [n for w in out["waves"] for n in w]
    assert sorted(placed) == sorted(m["name"] for m in mods)  # every module appears exactly once
    w = wave_of(out)
    for m in mods:
        for d in m["depends_on"]:
            assert w[d] <= w[m["name"]]  # dependencies never come later
    assert run(mods)["report"] == out["report"]  # and the answer never changes
