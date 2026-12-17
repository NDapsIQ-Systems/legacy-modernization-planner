"""Command line for the migration planner. Exit codes: 0 plan written, 1 inventory invalid, 2 usage error."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .graph import Thresholds, build_graph

MAX_BYTES = 2_000_000


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="legacy-planner", description="Plan a step-by-step legacy migration.")
    ap.add_argument("file", help="inventory JSON: a list of modules (see data/dispatch_console.json)")
    ap.add_argument("--format", choices=["md", "json"], default="md")
    ap.add_argument("--wrap-fan-in", type=int, default=4, help="dependents that call for an API first (default 4)")
    ap.add_argument("--extract-fan-in", type=int, default=2, help="most dependents for an easy extraction (default 2)")
    ap.add_argument("--busy", type=int, default=6, help="changes per year that count as busy (default 6)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    try:
        path = Path(args.file)
        if path.stat().st_size > MAX_BYTES:
            raise ValueError(f"file is larger than {MAX_BYTES} bytes")
        modules = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(modules, list):
            raise ValueError("the file must contain a JSON list of modules")
        thresholds = Thresholds(wrap_fan_in=args.wrap_fan_in, extract_fan_in=args.extract_fan_in, busy=args.busy)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    out = build_graph(thresholds).invoke({"modules": modules})
    if args.format == "json":
        result = {
            "errors": out["errors"], "waves": out.get("waves", []), "actions": out.get("actions", {}),
            "circular_groups": [u for u in out.get("units", []) if len(u) > 1],
        }
        print(json.dumps(result, indent=2))
    else:
        print(out["report"])
    return 1 if out["errors"] else 0
