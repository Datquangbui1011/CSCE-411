"""Draw the ER diagram with broken rules in red. Owner: Minh.

Used by `python run.py ... --draw results/diagram.png`, and for the poster.
"""

from __future__ import annotations

import math
import textwrap
from collections import defaultdict
from pathlib import Path

import matplotlib.patches as patches
import matplotlib.pyplot as plt
import networkx as nx

from .checks import VIOLATED, RuleResult
from .diagram import Diagram


def _wrap(text: str, width: int = 28) -> str:
    return "\n".join(textwrap.wrap(text.strip(), width=width))
def _compute_layout(G: nx.Graph) -> dict[str, tuple[float, float]]:
    """Tính tọa độ theo từng cụm liên thông để các cụm không đè lên nhau."""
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
            sub_pos = {nodes[0]: (0.0, 0.9), nodes[1]: (0.0, -0.9)}
        else:
            try:
                sub_pos = nx.kamada_kawai_layout(sub, scale=2.2)
            except Exception:
                sub_pos = nx.spring_layout(sub, seed=42, k=1.8, scale=2.2)

        xs = [p[0] for p in sub_pos.values()]
        ys = [p[1] for p in sub_pos.values()]
        min_x, max_x = min(xs), max(xs)
        mid_y = (min(ys) + max(ys)) / 2.0

        for node, (x, y) in sub_pos.items():
            pos[node] = (x - min_x + x_offset, y - mid_y)

        x_offset += (max_x - min_x) + 2.4  # Khoảng trống tách giữa các cụm

    return pos
def draw_diagram(diagram: Diagram, results: list[RuleResult], out_path: str | Path) -> None:
    """Save a PNG of the diagram to `out_path`.

    - One box per entity (diagram.entities) and one edge per relationship
      (diagram.relationships), labelled with the relationship's name and cardinality.
    - A result's rule.target is an entity name when rule.kind == "key", otherwise a
      relationship name. Draw an entity or edge in red when any of its results is VIOLATED,
      and show that result's fix as a label.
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
    entity_fixes: dict[str, list[str]] = defaultdict(list)
    rel_fixes: dict[str, list[str]] = defaultdict(list)
    violated_count = 0

    for res in results:
        if res.status != VIOLATED:
            continue
        violated_count += 1
        fix_text = getattr(res, "fix", "") or ""
        if res.rule.kind == "key":
            entity_fixes[res.rule.target].append(fix_text)
        else:
            rel_fixes[res.rule.target].append(fix_text)


    G = nx.Graph()
    for ent in entities:
        G.add_node(ent.name)
    for rel in relationships:
        G.add_edge(rel.left.entity, rel.right.entity)

    if len(G.nodes) == 0:
        pos = {}
    elif len(G.nodes) == 1:
        pos = {next(iter(G.nodes)): (0.0, 0.0)}
    else:
        try:
            pos = nx.kamada_kawai_layout(G, scale=2.5)
        except Exception:
            pos = nx.spring_layout(G, seed=42, k=1.8, scale=2.5)

    n_nodes = max(len(G.nodes), 3)
    fig_w = max(10.0, min(18.0, n_nodes * 2.2))
    fig_h = max(6.5, min(12.0, n_nodes * 1.4))
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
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
        is_err = rel.name in rel_fixes
        color = COLOR_ERR if is_err else COLOR_OK
        lw = 2.6 if is_err else 1.8


        label_lines = [f"{rel.name} ({rel.cardinality})"]
        if is_err:
            fixes = [f for f in rel_fixes[rel.name] if f]
            for f in fixes:
                label_lines.append(f"Fix: {_wrap(f, 30)}")
        edge_label = "\n".join(label_lines)

        if u == v:
            # Xử lý tự liên kết (self-relationship, vd: Employee supervises Employee)
            x, y = p1
            loop = patches.Arc(
                (x, y + 0.42), width=0.65, height=0.55,
                angle=0, theta1=-30, theta2=210,
                color=color, linewidth=lw, zorder=1,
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
                rad = 0.22 * rank

            edge = patches.FancyArrowPatch(
                p1, p2,
                connectionstyle=f"arc3,rad={rad}",
                color=color, linewidth=lw, zorder=1,
            )
            ax.add_patch(edge)

            # Tính vị trí đặt nhãn ở giữa cạnh
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            dist = math.hypot(dx, dy) or 1.0
            nx_vec, ny_vec = -dy / dist, dx / dist
            offset = rad * dist * 0.45 if rad != 0 else 0.0
            lx, ly = mx + nx_vec * offset, my + ny_vec * offset

        ax.text(
            lx, ly, edge_label,
            fontsize=8.0,
            fontweight="bold" if is_err else "normal",
            color=color,
            ha="center", va="center",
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
        is_err = ent.name in entity_fixes
        color = COLOR_ERR if is_err else COLOR_OK

        pk_str = ", ".join(ent.key) if getattr(ent, "key", None) else ""
        lines = [ent.name]
        if pk_str:
            lines.append(f"PK: {pk_str}")
        if is_err:
            fixes = [f for f in entity_fixes[ent.name] if f]
            for f in fixes:
                lines.append(f"Fix: {_wrap(f, 26)}")
        box_text = "\n".join(lines)

        ax.text(
            x, y, box_text,
            fontsize=9.0,
            fontweight="bold",
            color=color,
            ha="center", va="center",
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
        fontsize=12.5, fontweight="bold",
        color=COLOR_ERR if violated_count else "#15803D",
        pad=16,
    )

    legend_handles = [
        patches.Patch(facecolor=FILL_OK, edgecolor=COLOR_OK, label="Valid entity / rule"),
        patches.Patch(facecolor=FILL_ERR, edgecolor=COLOR_ERR, label="Violated rule (red + fix)"),
    ]
    ax.legend(handles=legend_handles, loc="lower right", fontsize=8.5, frameon=True)

    ax.autoscale_view()
    ax.margins(0.22)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    plt.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
