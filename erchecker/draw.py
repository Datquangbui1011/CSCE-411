"""Draw the ER diagram with broken rules in red. Owner: Minh.

Used by `python run.py ... --draw results/diagram.png`, and for the poster.
"""

from __future__ import annotations

from pathlib import Path

from .checks import RuleResult
from .diagram import Diagram


def draw_diagram(diagram: Diagram, results: list[RuleResult], out_path: str | Path) -> None:
    """Save a PNG of the diagram to `out_path`.

    - One box per entity (diagram.entities) and one edge per relationship
      (diagram.relationships), labelled with the relationship's name and cardinality.
    - A result's rule.target is an entity name when rule.kind == "key", otherwise a
      relationship name. Draw an entity or edge in red when any of its results is VIOLATED,
      and show that result's fix as a label.
    - Use networkx for the layout and matplotlib to draw and save.
    """
    raise NotImplementedError
