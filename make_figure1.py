"""Generate Figure 1: End-to-end ER Diagram Constraint Checker pipeline."""

from pathlib import Path
import matplotlib.patches as patches
import matplotlib.pyplot as plt


def draw_box(ax, x, y, w, h, title, body, facecolor, edgecolor, title_color="#0F172A"):
    box = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.04,rounding_size=0.12",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=1.6,
        zorder=3,
    )
    ax.add_patch(box)
    ax.text(
        x + w / 2,
        y + h - 0.28,
        title,
        fontsize=9.5,
        fontweight="bold",
        color=title_color,
        ha="center",
        va="top",
        zorder=4,
    )
    ax.text(
        x + w / 2,
        y + h - 0.56,
        body,
        fontsize=8.2,
        color="#334155",
        ha="center",
        va="top",
        linespacing=1.35,
        zorder=4,
    )


def draw_arrow(ax, x1, y1, x2, y2):
    arrow = patches.FancyArrowPatch(
        (x1, y1),
        (x2, y2),
        arrowstyle="-|>,head_length=6,head_width=3.5",
        color="#475569",
        linewidth=1.6,
        zorder=2,
    )
    ax.add_patch(arrow)


def main(out_path: str = "results/figure1_pipeline.png") -> None:
    fig, ax = plt.subplots(figsize=(13, 5.2))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 5.2)
    ax.axis("off")

    # Stage headers
    headers = [
        (1.5, "1. Inputs"),
        (4.45, "2. Parse & Load"),
        (7.75, "3. Constraint Checker"),
        (11.4, "4. Outputs"),
    ]
    for hx, text in headers:
        ax.text(hx, 4.92, text, fontsize=10.5, fontweight="bold", color="#1E293B", ha="center", va="center")

    # Stage 1: Inputs
    draw_box(
        ax, 0.3, 2.85, 2.4, 1.35,
        "ER Diagram (JSON)",
        "Entities, primary keys,\nrelationships, cardinality\n& participation rules",
        facecolor="#EFF6FF", edgecolor="#2563EB",
    )
    draw_box(
        ax, 0.3, 0.90, 2.4, 1.35,
        "Real Database",
        "SQLite database file\nor folder of CSV tables\n(Chinook, Northwind, Sakila)",
        facecolor="#EFF6FF", edgecolor="#2563EB",
    )

    # Stage 2: Loader & Rule Builder
    draw_box(
        ax, 3.4, 1.65, 2.1, 1.85,
        "Loader & Rule Builder",
        "diagram.py + loader.py\n\nLoads tables into pandas\n& builds 4 rule types:\nKey, FK, Card., Part.",
        facecolor="#F8FAFC", edgecolor="#475569",
    )

    # Stage 3: Checker container + Method A / Method B
    container = patches.FancyBboxPatch(
        (6.05, 0.65), 3.4, 3.85,
        boxstyle="round,pad=0.04,rounding_size=0.14",
        facecolor="#FAFAFA", edgecolor="#94A3B8",
        linewidth=1.3, linestyle="--", zorder=1,
    )
    ax.add_patch(container)
    ax.text(7.75, 4.35, "checks.py (single checker, two settings)", fontsize=8.0, color="#64748B", ha="center", va="center")

    draw_box(
        ax, 6.25, 2.75, 3.0, 1.35,
        "Method A: Strict",
        "Exact value matching\nNo cleaning, threshold = 0%\n(1 bad row flags the rule)",
        facecolor="#FFF7ED", edgecolor="#EA580C", title_color="#9A3412",
    )
    draw_box(
        ax, 6.25, 0.90, 3.0, 1.35,
        "Method B: Clean + Tolerant",
        "Trim spaces, ignore case,\nstrip hidden chars (clean.py)\nThreshold X in {0%, 1%, 5%}",
        facecolor="#F0FDF4", edgecolor="#16A34A", title_color="#166534",
    )

    # Stage 4: Outputs
    draw_box(
        ax, 10.1, 2.85, 2.6, 1.35,
        "Validation Report",
        "VALID / VIOLATED per rule,\nevidence rows, suggested fix,\noverall score (Text / JSON)",
        facecolor="#F5F3FF", edgecolor="#7C3AED", title_color="#5B21B6",
    )
    draw_box(
        ax, 10.1, 0.90, 2.6, 1.35,
        "Red-Edge ER Diagram",
        "Visual PNG (draw.py)\nBroken rules highlighted in red\nwith fix labels",
        facecolor="#FEF2F2", edgecolor="#DC2626", title_color="#991B1B",
    )

   
    draw_arrow(ax, 2.75, 3.52, 3.35, 2.85)
    draw_arrow(ax, 2.75, 1.57, 3.35, 2.30)

    # Arrows: Stage 2 -> Stage 3
    draw_arrow(ax, 5.55, 2.85, 6.20, 3.42)
    draw_arrow(ax, 5.55, 2.30, 6.20, 1.57)

    
    draw_arrow(ax, 9.50, 3.10, 10.05, 3.52)
    draw_arrow(ax, 9.50, 2.00, 10.05, 1.57)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Saved Figure 1 to {out}")


if __name__ == "__main__":
    main()