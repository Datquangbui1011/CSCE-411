"""Run both methods on labeled cases and save the scores.

From the repo root:
    python -m bench.run_experiments --cases data/cases --out results

Each case folder has the changed diagrams, their labels, and a meta.json that points
to the original data. Each row in case_scores.csv shows how one method did on one
case at one threshold on clean data or one of the two dirty copies.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from bench.inject_dirty import dirty_copy
from erchecker.checks import CHECKS, METHOD_A, VIOLATED, Tables, decide, method_b
from erchecker.diagram import Diagram, load_diagram
from erchecker.loader import load_tables

THRESHOLDS = (0.0, 0.01, 0.05)
DATA_VERSIONS = ("clean", "fixable", "unfixable")
SCALES = (1, 10, 100)


@dataclass
class CaseLabels:
    error_type: str
    rule_ids: set[str] = field(default_factory=set)


def load_labels(path: Path) -> dict[str, CaseLabels]:
    """Group the broken rules by case so we can check what each method caught."""
    cases: dict[str, CaseLabels] = {}
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        if not {"case_id", "error_type", "rule_id"}.issubset(reader.fieldnames or []):
            raise ValueError(f"{path} must contain case_id, error_type and rule_id columns")
        for row in reader:
            case_id, error_type, rule_id = row["case_id"], row["error_type"], row["rule_id"]
            if not all((case_id, error_type, rule_id)):
                raise ValueError(f"{path}:{reader.line_num}: incomplete label")
            if case_id not in cases:
                cases[case_id] = CaseLabels(error_type)
            case = cases[case_id]
            if error_type != case.error_type:
                raise ValueError(f"{path}:{reader.line_num}: conflicting error types for {case_id}")
            case.rule_ids.add(rule_id)
    return cases


def score(predicted: set[str], expected: set[str]) -> tuple[int, int, int]:
    """Count the rules we caught, the false alarms, and the ones we missed."""
    return len(predicted & expected), len(predicted - expected), len(expected - predicted)


def score_case(diagram: Diagram, tables: Tables, expected: set[str], cache=None):
    """Reuse unchanged rules across diagrams that see the same rows."""
    if cache is None:
        cache = {}
    # A case can share counts only with cases that see the same snapshot of the tables.
    if cache.get("tables") is not tables:
        cache.clear()
        cache["tables"] = tables
    for method, settings in [("A", METHOD_A), ("B", method_b(0))]:
        counts = {}
        for rule in diagram.rules():
            if rule.kind == "key":
                context = (diagram.entities[rule.target],)
            else:
                rel = diagram.relationships[rule.target]
                context = (rel, diagram.entities[rel.left.entity], diagram.entities[rel.right.entity])
            key = (method, rule, context)
            if key not in cache:
                result = CHECKS[rule.kind](rule, diagram, tables, settings)
                cache[key] = (result.violating, result.total)
            counts[rule.id] = cache[key]
        # Each threshold uses the same counts, so we only clean the rows once.
        for threshold in (THRESHOLDS if method == "B" else (0.0,)):
            predicted = {name for name, (bad, total) in counts.items() if decide(bad, total, threshold) == VIOLATED}
            yield method, threshold, *score(predicted, expected)


def summarize(scores: pd.DataFrame) -> pd.DataFrame:
    """Pool the rule counts first, so each flag or missed rule counts once."""
    groups = ["method", "threshold", "seed", "dirt_rate_setting"]
    summaries = []
    for detail in ([], ["error_type"], ["data_version"], ["error_type", "data_version"]):
        totals = scores.groupby(groups + detail, as_index=False)[["tp", "fp", "fn"]].sum()
        tp, fp, fn = (totals[name] for name in ("tp", "fp", "fn"))
        totals["precision"] = tp.div(tp + fp)
        totals["recall"] = tp.div(tp + fn).fillna(0)
        totals["f1"] = (2 * tp).div(2 * tp + fp + fn).fillna(0)
        for name in ("error_type", "data_version"):
            if name not in detail:
                totals[name] = "all"
        summaries.append(totals)
    return pd.concat(summaries, ignore_index=True)


def input_path(folder: Path, meta: dict, key: str) -> Path:
    path = Path(meta[key])
    if path.is_absolute():
        return path
    if meta.get("path_base") == "case_folder":
        return (folder / path).resolve()
    # Older generators recorded paths from the project root.
    for base in (*folder.resolve().parents, Path(__file__).resolve().parents[1], Path.cwd()):
        if (base / path).exists():
            return base / path
    raise FileNotFoundError(f"{folder}/meta.json: cannot locate {key} file {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score both methods on clean and dirty data.")
    parser.add_argument("--cases", type=Path, required=True, help="A case folder or its parent")
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--dirt-rate", type=float, nargs="+", default=[0.01], help="Share to change in each dirty copy (default: 0.01)")
    parser.add_argument("--seed", type=int, default=0, help="Use the same seed to repeat a run (default: 0)")
    args = parser.parse_args(argv)
    if not all(0 <= rate <= 1 for rate in args.dirt_rate):
        parser.error("--dirt-rate must be between 0 and 1")
    if args.seed < 0:
        parser.error("--seed must be zero or greater")

    folders = [args.cases] if (args.cases / "labels.csv").is_file() else sorted(
        path.parent for path in args.cases.glob("*/labels.csv")
    )
    if not folders:
        parser.error(f"Could not find any labels.csv files in {args.cases}")

    rows = []
    for folder in folders:
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        clean = load_tables(input_path(folder, meta, "data"))
        reference = load_diagram(input_path(folder, meta, "correct_diagram"))
        labels_by_case = load_labels(folder / "labels.csv")
        if len(labels_by_case) != meta["cases"]:
            raise ValueError(f"{folder}: case count in labels.csv differs from meta.json")
        cases = [
            (case_id, labels, load_diagram(folder / f"{case_id}.json"))
            for case_id, labels in labels_by_case.items()
        ]
        for setting in dict.fromkeys(args.dirt_rate):
            for version in DATA_VERSIONS:
                print(f"{folder.name}: scoring {len(cases)} cases on {version} data ({setting:.0%} dirt setting)", flush=True)
                # Give every case the same dirty rows so the comparison is fair.
                rate = 0.0 if version == "clean" else setting
                tables = clean if version == "clean" else dirty_copy(clean, reference, version, rate, args.seed)
                cache = {}
                for case_id, labels, diagram in cases:
                    for counts in score_case(diagram, tables, labels.rule_ids, cache):
                        rows.append((folder.name, case_id, labels.error_type, version, *counts, rate, args.seed, setting))

    args.out.mkdir(parents=True, exist_ok=True)
    output = args.out / "case_scores.csv"
    columns = ["dataset", "case_id", "error_type", "data_version", "method", "threshold",
               "tp", "fp", "fn", "dirt_rate", "seed", "dirt_rate_setting"]
    scores = pd.DataFrame(rows, columns=columns)
    scores.to_csv(output, index=False)
    summarize(scores).to_csv(args.out / "metrics.csv", index=False)
    print(f"Wrote {len(rows)} scores to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
