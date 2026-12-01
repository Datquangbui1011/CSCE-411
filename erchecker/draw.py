"""Draw the ER diagram with broken rules in red. Owner: Minh.

Used by `python run.py ... --draw results/diagram.png`, and for the poster.
"""

from __future__ import annotations

import textwrap
from collections import defaultdict
from pathlib import Path

import matplotlib.patches as patches
import matplotlib.pyplot as plt
import networkx as nx

from .checks import VIOLATED, RuleResult
from .diagram import Diagram


def _compute_layout(G: nx.Graph) -> dict[str, tuple[float, float]]:
    """Compute coordinates per connected component so clusters do not overlap."""
    if len(G.nodes) == 0:
        return {}

    pos: dict[str, tuple[float, float]] = {}
    x_offset = 0.0
    components = sorted(nx.connected_components(G), key=len, reverse=True)

    for comp in components:
        sub = G.subgraph(comp)
        if len(sub) == 1:
            sub_pos = {next(iter(sub.nodes)): (0.0, 0.0)}
        elif len(sub) == 2:
            nodes = list(sub.nodes)
            sub_pos = {nodes[0]: (0.0, 1.0), nodes[1]: (0.0, -1.0)}
        else:
            try:
                sub_pos = nx.kamada_kawai_layout(sub, scale=2.4)
            except Exception:
                sub_pos = nx.spring_layout(sub, seed=42, k=1.8, scale=2.4)

        xs = [p[0] for p in sub_pos.values()]
        ys = [p[1] for p in sub_pos.values()]
        min_x, max_x = min(xs), max(xs)
        mid_y = (min(ys) + max(ys)) / 2.0

        for node, (x, y) in sub_pos.items():
            pos[node] = (x - min_x + x_offset, y - mid_y)

        x_offset += (max_x - min_x) + 2.6

    return pos


def draw_diagram(diagram: Diagram, results: list[RuleResult], out_path: str | Path) -> None:
    """Save a PNG of the diagram to `out_path`.

    - One box per entity (diagram.entities) and one edge per relationship
      (diagram.relationships), labelled with the relationship's name and cardinality.
    - A result's rule.target is an entity name when rule.kind == "key", otherwise a
      relationship name. Draw an entity or edge in red when any of its results is VIOLATED,
      and show concise error tags on the graph with full fixes listed underneath.
    - Use networkx for the layout and matplotlib to draw and save.
    """
    entities = (
        list(diagram.entities.values())
        if isinstance(diagram.entities, dict)
        else list(diagram.entities)
    )
    relationships = (
        list(diagram.relationships.values())
        if isinstance(diagram.relationships, dict)
        else list(diagram.relationships)
    )

    entity_errors: dict[str, list[str]] = defaultdict(list)
    rel_errors: dict[str, list[str]] = defaultdict(list)
    fix_entries: list[str] = []

    for res in results:
        if res.status != VIOLATED:
            continue
        kind = res.rule.kind
        target = res.rule.target
        rule_id = getattr(res.rule, "id", f"{kind}:{target}")
        fix_text = (getattr(res, "fix", "") or "").strip()

        if kind == "key":
            if kind not in entity_errors[target]:
                entity_errors[target].append(kind)
        else:
            if kind not in rel_errors[target]:
                rel_errors[target].append(kind)

        entry = f"• [{rule_id}] {fix_text}" if fix_text else f"• [{rule_id}] Violated"
        fix_entries.append(entry)

    violated_count = len(fix_entries)

    G = nx.Graph()
    for ent in entities:
        G.add_node(ent.name)
    for rel in relationships:
        G.add_edge(rel.left.entity, rel.right.entity)

    pos = _compute_layout(G)

    # Wrap full fix lines to calculate bottom panel height dynamically
    wrapped_fixes: list[str] = []
    for entry in fix_entries:
        wrapped_fixes.extend(textwrap.wrap(entry, width=95, subsequent_indent="   "))

    n_nodes = max(len(G.nodes), 3)
    fig_w = max(10.0, min(18.0, n_nodes * 2.2))
    graph_h = max(6.0, min(11.0, n_nodes * 1.35))

    if wrapped_fixes:
        panel_h = max(1.3, 0.45 + 0.28 * len(wrapped_fixes))
        fig, (ax, ax_fix) = plt.subplots(
            2,
            1,
            figsize=(fig_w, graph_h + panel_h),
            gridspec_kw={"height_ratios": [graph_h, panel_h], "hspace": 0.08},
        )
        ax_fix.axis("off")
    else:
        fig, ax = plt.subplots(figsize=(fig_w, graph_h))
        ax_fix = None

    ax.set_aspect("equal")
    ax.axis("off")

    COLOR_OK = "#1E293B"
    COLOR_ERR = "#D32F2F"
    FILL_OK = "#EFF6FF"
    FILL_ERR = "#FFEBEE"

    pair_rels: dict[tuple[str, str], list[int]] = defaultdict(list)
    for idx, rel in enumerate(relationships):
        pair = tuple(sorted((rel.left.entity, rel.right.entity)))
        pair_rels[pair].append(idx)

    for idx, rel in enumerate(relationships):
        u, v = rel.left.entity, rel.right.entity
        p1, p2 = pos[u], pos[v]
        is_err = rel.name in rel_errors
        color = COLOR_ERR if is_err else COLOR_OK
        lw = 2.6 if is_err else 1.8

        label_lines = [f"{rel.name} ({rel.cardinality})"]
        if is_err:
            kinds = ", ".join(rel_errors[rel.name])
            label_lines.append(f"{kinds} ✗")
        edge_label = "\n".join(label_lines)

        if u == v:
            x, y = p1
            loop = patches.Arc(
                (x, y + 0.42),
                width=0.65,
                height=0.55,
                angle=0,
                theta1=-30,
                theta2=210,
                color=color,
                linewidth=lw,
                zorder=1,
            )
            ax.add_patch(loop)
            lx, ly = x, y + 0.78
        else:
            pair = tuple(sorted((u, v)))
            siblings = pair_rels[pair]
            if len(siblings) == 1:
                rad = 0.0
            else:
                rank = siblings.index(idx) - (len(siblings) - 1) / 2.0
                rad = 0.28 * rank
                if (u, v) != pair:
                    rad = -rad

            edge = patches.FancyArrowPatch(
                p1,
                p2,
                connectionstyle=f"arc3,rad={rad}",
                color=color,
                linewidth=lw,
                zorder=1,
            )
            ax.add_patch(edge)

            # Exact midpoint of matplotlib's arc3 quadratic Bezier curve
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            bx, by = rad * dy, -rad * dx
            lx = mx + 0.5 * bx
            ly = my + 0.5 * by

            if rad != 0 and abs(bx) >= abs(by):
                ha = "left" if bx > 0 else "right"
                lx += 0.12 if bx > 0 else -0.12
            else:
                ha = "center"

        ax.text(
            lx,
            ly,
            edge_label,
            fontsize=8.0,
            fontweight="bold" if is_err else "normal",
            color=color,
            ha=ha if u != v else "center",
            va="center",
            bbox=dict(
                boxstyle="round,pad=0.25",
                facecolor="#FFF5F5" if is_err else "white",
                edgecolor=COLOR_ERR if is_err else "#CBD5E1",
                linewidth=1.0 if is_err else 0.7,
                alpha=0.95,
            ),
            zorder=4,
        )

    for ent in entities:
        x, y = pos[ent.name]
        is_err = ent.name in entity_errors
        color = COLOR_ERR if is_err else COLOR_OK

        pk_str = ", ".join(ent.key) if getattr(ent, "key", None) else ""
        lines = [ent.name]
        if pk_str:
            lines.append(f"PK: {pk_str}")
        if is_err:
            lines.append("key ✗")
        box_text = "\n".join(lines)

        ax.text(
            x,
            y,
            box_text,
            fontsize=9.0,
            fontweight="bold",
            color=color,
            ha="center",
            va="center",
            bbox=dict(
                boxstyle="round,pad=0.45",
                facecolor=FILL_ERR if is_err else FILL_OK,
                edgecolor=color,
                linewidth=2.4 if is_err else 1.6,
            ),
            zorder=5,
        )

    status_str = f"{violated_count} violated rule(s)" if violated_count else "All rules VALID"
    ax.set_title(
        f"ER Diagram: {diagram.name}  —  {status_str}",
        fontsize=12.5,
        fontweight="bold",
        color=COLOR_ERR if violated_count else "#15803D",
        pad=16,
    )

    legend_handles = [
        patches.Patch(facecolor=FILL_OK, edgecolor=COLOR_OK, label="Valid entity / rule"),
        patches.Patch(facecolor=FILL_ERR, edgecolor=COLOR_ERR, label="Violated rule (see fixes below)"),
    ]
    ax.legend(handles=legend_handles, loc="lower right", fontsize=8.5, frameon=True)

    ax.autoscale_view()
    ax.margins(0.24)

    # Render full suggested fixes panel underneath the diagram
    if ax_fix is not None:
        panel_text = "Suggested Fixes:\n" + "\n".join(wrapped_fixes)
        ax_fix.text(
            0.02,
            0.92,
            panel_text,
            transform=ax_fix.transAxes,
            fontsize=8.5,
            color="#7F1D1D",
            ha="left",
            va="top",
            linespacing=1.4,
            bbox=dict(
                boxstyle="round,pad=0.6",
                facecolor="#FFF5F5",
                edgecolor=COLOR_ERR,
                linewidth=1.2,
            ),
        )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)