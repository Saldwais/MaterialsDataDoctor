"""Command line entry point for MaterialsDataDoctor."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .doctor import DataFormatError, human_report, normalized_csv, summary_csv, validate
from .screening import screen, screening_summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="materialsdatadoctor",
        description="Validate explicit-unit measurement CSVs without inferring missing data.",
    )
    parser.add_argument("input", type=Path, help="UTF-8 measurement CSV")
    parser.add_argument("--json", type=Path, help="write complete machine-readable validation report")
    parser.add_argument("--csv", type=Path, help="write normalized accepted rows, preserving originals")
    parser.add_argument("--summary-csv", type=Path, help="write descriptive repeat-group summary")
    parser.add_argument("--limits", type=Path, help="optional explicit-unit JSON numeric screening limits")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--plan", type=Path, help="expected sample groups and minimum accepted replicates (JSON array)")
    args = parser.parse_args(argv)
    try:
        paths = [p.resolve() for p in (args.input, args.limits, args.plan, args.json, args.csv, args.summary_csv) if p is not None]
        if len(set(paths)) != len(paths):
            raise ValueError("input and output paths must differ")
        # Avoid accidental overwrites, including hardlinked existing files.
        for p in (args.json, args.csv, args.summary_csv):
            if p is not None and p.exists():
                raise FileExistsError(f"output already exists: {p}")
        report = validate(args.input.read_bytes())
        if args.limits:
            report["screening"] = screen(report, args.limits.read_bytes())
        if args.plan:
            from .completeness import check_plan
            report["completeness"] = check_plan(report, args.plan.read_bytes())
        if args.json:
            with args.json.open("x", encoding="utf-8", newline="\n") as out:
                out.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        if args.csv:
            with args.csv.open("x", encoding="utf-8", newline="") as out:
                out.write(normalized_csv(report))
        if args.summary_csv:
            with args.summary_csv.open("x", encoding="utf-8", newline="") as out:
                out.write(summary_csv(report))
    except (OSError, ValueError, DataFormatError) as exc:
        print(f"materialsdatadoctor: {exc}", file=sys.stderr)
        return 2
    print(human_report(report))
    if args.limits:
        print(screening_summary(report))
    if args.plan:
        completeness = report["completeness"]
        complete = sum(g["status"] == "complete" for g in completeness["groups"])
        print(f"Experiment plan: {complete}/{len(completeness['groups'])} groups complete")
        for g in completeness["groups"]:
            if g["status"] != "complete":
                print(f"  {g['sample_id']!r} {g['measurement_type']}: "
                      f"{g['accepted_replicates']}/{g['min_replicates']} accepted; "
                      f"needs {g['missing_replicates']} more")
        for g in completeness["unexpected_groups"]:
            print(f"  Unplanned group: {g['sample_id']!r} {g['measurement_type']}")
        if not completeness["complete"]:
            return 1
    return 1 if report["counts"]["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
