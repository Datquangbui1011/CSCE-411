"""Build the paper's tables and figures from the two benchmark CSVs."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

VERSIONS = ["clean", "fixable", "unfixable"]
ERRORS = ["key", "foreign_key", "cardinality", "participation"]
METHODS = ["A", "B 0%", "B 1%", "B 5%"]
COLORS = ["#263e56", "#097b79", "#d08012", "#87498d"]


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=240, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def accuracy_figures(folder):
    metrics = pd.read_csv(folder / "metrics.csv")
    metrics["setting"] = [
        "A" if method == "A" else f"B {threshold:.0%}"
        for method, threshold in zip(metrics.method, metrics.threshold)
    ]
    by_version = metrics[metrics.error_type == "all"]
    table2 = by_version.pivot(index="data_version", columns="setting", values=["precision", "recall", "f1"])
    table2 = table2.swaplevel(axis=1).reindex(index=VERSIONS + ["all"],
        columns=pd.MultiIndex.from_product([METHODS, ["precision", "recall", "f1"]]))
    table2.to_csv(folder / "table2.csv")

    by_error = metrics[metrics.data_version == "all"]
    table3 = by_error.pivot(index="error_type", columns="setting", values="f1").loc[ERRORS, METHODS]
    table3.to_csv(folder / "table3.csv")

    fig, ax = plt.subplots(figsize=(6.7, 2.4))
    x = np.arange(len(ERRORS))
    for i, method in enumerate(METHODS):
        ax.bar(x + (i - 1.5) * .19, table3[method], width=.18, color=COLORS[i], label=method)
    ax.set(xticks=x, xticklabels=["Key", "Foreign key", "Cardinality", "Participation"],
           ylabel="Pooled F1", ylim=(0, 1.04))
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(.5, 1.28), frameon=False)
    save(fig, folder / "figure2.png")

    fig, ax = plt.subplots(figsize=(6.7, 2.4))
    curves = by_version[(by_version.method == "B") & by_version.data_version.isin(VERSIONS)]
    curves = curves.pivot(index="threshold", columns="data_version", values="f1")
    drawn = set()
    for version, color, marker in zip(VERSIONS, COLORS, ["o", "s", "^"]):
        if version in drawn:
            continue
        matching = [v for v in VERSIONS if curves[v].equals(curves[version])]
        drawn.update(matching)
        label = " / ".join(v.capitalize() for v in matching)
        ax.plot(100 * curves.index, curves[version], marker=marker, color=color, label=label)
    ax.set(xlabel="Allowed violations (%)", ylabel="Method B F1", xticks=[0, 1, 5], ylim=(0, 1.06))
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(.5, 1.28), frameon=False)
    save(fig, folder / "figure3.png")



def runtime_figure(folder):
    runtime = pd.read_csv(folder / "runtime.csv")
    fig, axes = plt.subplots(1, 3, figsize=(6.8, 2.5), sharey=True)
    for ax, (name, group) in zip(axes, runtime.groupby("dataset", sort=True)):
        for (method, data), color in zip(group.groupby("method", sort=True), COLORS):
            data = data.sort_values("scale")
            ax.plot(data.scale, data.seconds, marker="o", label=method, color=color)
        ax.set(xscale="log", yscale="log", title=name.capitalize(), xticks=[1, 10, 100],
               xticklabels=["1×", "10×", "100×"])
        ax.grid(axis="y", alpha=.2)
    axes[0].set_ylabel("Checker time (seconds)")
    axes[0].legend(frameon=False)
    save(fig, folder / "figure4.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    folder = parser.parse_args().out
    accuracy_figures(folder)
    runtime_figure(folder)
