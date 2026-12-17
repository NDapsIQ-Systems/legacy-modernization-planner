import json
from pathlib import Path

from legacy_planner.cli import main

SAMPLE = str(Path(__file__).parents[1] / "data" / "dispatch_console.json")


def test_markdown_plan(capsys):
    assert main([SAMPLE]) == 0
    assert "# Migration plan" in capsys.readouterr().out


def test_json_plan_and_threshold_flags(capsys):
    assert main([SAMPLE, "--format", "json", "--wrap-fan-in", "10"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["actions"]["db_access"] != "wrap with an API first"
    assert ["jobs", "scheduler"] in data["circular_groups"]


def test_invalid_inventory_exits_1(tmp_path, capsys):
    f = tmp_path / "bad.json"
    f.write_text('[{"name": "a", "depends_on": ["ghost"]}]', encoding="utf-8")
    assert main([str(f)]) == 1
    assert "ghost" in capsys.readouterr().out


def test_usage_errors_exit_2(tmp_path, capsys):
    assert main([str(tmp_path / "missing.json")]) == 2
    not_a_list = tmp_path / "x.json"
    not_a_list.write_text('{"a": 1}', encoding="utf-8")
    assert main([str(not_a_list)]) == 2
    broken = tmp_path / "y.json"
    broken.write_text("{nope", encoding="utf-8")
    assert main([str(broken)]) == 2
    assert main([SAMPLE, "--busy", "0"]) == 2
    assert "error:" in capsys.readouterr().err
