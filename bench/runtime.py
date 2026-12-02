"""Time the checker on 1, 10, and 100 copies of each clean database."""

import argparse
from pathlib import Path
from time import perf_counter

import pandas as pd

from erchecker.clean import normalize
from bench.inject_dirty import dirt_columns
from bench.run_experiments import SCALES
from erchecker.checks import METHOD_A, VIOLATED, method_b, run_checks
from erchecker.diagram import load_diagram
from erchecker.loader import load_tables


def key_stride(tables, columns):
    """Find an offset big enough to keep numeric IDs from different copies apart."""
    low = high = 0
    for table, column in columns:
        values = tables[table][column].dropna()
        if values.empty:
            continue
        if pd.api.types.is_integer_dtype(values):
            low = min(low, int(values.min()))
            high = max(high, int(values.max()))
        elif not values.map(lambda v: isinstance(v, str) and "|" not in normalize(v)).all():
            raise ValueError(f"Expected an integer or text ID without '|' in {table}.{column}")
    return high - low + 1


def scaled_batch(tables, columns, stride, start, count):
    """Copy every row and move its keys and references into the same copy."""
    copies = []
    for number in range(start, start + count):
        part = {name: frame.copy(deep=False) for name, frame in tables.items()}
        if number:
            for table, column in columns:
                values = tables[table][column]
                if pd.api.types.is_integer_dtype(values):
                    part[table][column] = values + number * stride
                else:
                    part[table][column] = values.map(
                        lambda v: f"{number}|{v}" if isinstance(v, str) and v else v
                    )
        copies.append(part)
    if count == 1:
        return copies[0]
    return {name: pd.concat([part[name] for part in copies], ignore_index=True) for name in tables}


def benchmark(data, diagram_file, batch_rows):
    diagram = load_diagram(diagram_file)
    tables = load_tables(data)
    columns = dirt_columns(diagram)
    stride = key_stride(tables, columns)
    rows = sum(map(len, tables.values()))
    for scale in SCALES:
        batch_size = min(scale, max(1, batch_rows // max(rows, 1))) if batch_rows else scale
        seconds = {"A": 0.0, "B": 0.0}
        batches = 0
        for start in range(0, scale, batch_size):
            batch = scaled_batch(tables, columns, stride, start, min(batch_size, scale - start))
            batches += 1
            for method, settings in [("A", METHOD_A), ("B", method_b(0))]:
                before = perf_counter()
                results, skipped = run_checks(diagram, batch, settings)
                seconds[method] += perf_counter() - before
                if skipped or any(r.status == VIOLATED for r in results):
                    raise ValueError(f"Invalid scaled data for {data.stem}, copy {start}, method {method}")
            del batch
        for method, elapsed in seconds.items():
            print(f"{data.stem} {scale}x {method}: {elapsed:.3f}s ({batches} batches)", flush=True)
            yield dict(dataset=data.stem, scale=scale, rows=rows * scale, method=method,
                       seconds=elapsed, batches=batches, copies_per_batch=batch_size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/databases"))
    parser.add_argument("--diagrams", type=Path, default=Path("data/diagrams"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--batch-rows", type=int, default=0,
                        help="Split at copy boundaries near this row count. Zero runs each scale in memory.")
    args = parser.parse_args()
    if args.batch_rows < 0:
        parser.error("--batch-rows must be zero or greater")
    results = []
    for path in sorted(args.diagrams.glob("*.json")):
        results.extend(benchmark(args.data / f"{path.stem}.db", path, args.batch_rows))
    if not results:
        parser.error("No diagram JSON files found")
    args.out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(results).to_csv(args.out / "runtime.csv", index=False)


if __name__ == "__main__":
    main()
