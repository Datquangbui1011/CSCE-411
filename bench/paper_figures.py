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


def accuracy_figures(folder, dirt_rate=.01, seed=0):
    metrics = pd.read_csv(folder / "metrics.csv")
    metrics["setting"] = [
        "A" if method == "A" else f"B {threshold:.0%}"
        for method, threshold in zip(metrics.method, metrics.threshold)
    ]
    runs = metrics[metrics.seed == seed]
    metrics = runs[runs.dirt_rate_setting == dirt_rate]
    if metrics.empty:
        raise ValueError(f"No metrics for seed {seed} at {dirt_rate:.1%} dirt")
    by_version = metrics[metrics.error_type == "all"]
    table2 = by_version.pivot(index="data_version", columns="setting", values=["precision", "recall", "f1"])
    table2 = table2.swaplevel(axis=1).reindex(index=VERSIONS + ["all"],
        columns=pd.MultiIndex.from_product([METHODS, ["precision", "recall", "f1"]]))
    table2.to_csv(folder / "table2.csv", na_rep="–")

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

    fig, (ax, rates_ax) = plt.subplots(1, 2, figsize=(7.2, 3.1))
    ax.set_title(f"Tolerance at {dirt_rate:.0%} dirt", fontsize=10)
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
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    pooled = runs[(runs.error_type == "all") & (runs.data_version == "all")]
    for method, color, marker in zip(METHODS, COLORS, ["o", "s", "^", "D"]):
        curve = pooled[pooled.setting == method].sort_values("dirt_rate_setting")
        rates_ax.plot(100 * curve.dirt_rate_setting, curve.f1, marker=marker, color=color, label=method)
    rates_ax.set(xlabel="Injected dirt (%)", ylabel="Pooled F1", ylim=(0, 1.06),
                 xticks=100 * np.sort(pooled.dirt_rate_setting.unique()))
    rates_ax.set_title("All three data versions", fontsize=10)
    rates_ax.legend(ncol=2, fontsize=8, loc="best", frameon=False)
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
    axes[0].set_ylabel("Total batch time (seconds)")
    axes[0].legend(frameon=False)
    save(fig, folder / "figure4.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--dirt-rate", type=float, default=.01, help="Rate for Tables 2–3 and the threshold plot")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    accuracy_figures(args.out, args.dirt_rate, args.seed)
    runtime_figure(args.out)
