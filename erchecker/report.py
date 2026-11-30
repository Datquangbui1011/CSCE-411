"""Turn check results into a text report or a JSON-ready dict."""

from __future__ import annotations

from typing import Any

from .checks import VALID, VIOLATED, RuleResult

EVIDENCE_SHOWN = 3  # example rows printed for each violated rule


def score(results: list[RuleResult]) -> float:
    """Share of checked rules that are VALID."""
    if not results:
        return 0.0
    return sum(r.status == VALID for r in results) / len(results)


def format_text(results: list[RuleResult]) -> str:
    if not results:
        return "No rules were checked."
    width = max(len(r.rule.id) for r in results)
    pad = " " * (width + 2)
    lines = [f"{'RULE':<{width}}  {'STATUS':<8}  BROKEN / CHECKED"]
    for r in results:
        lines.append(f"{r.rule.id:<{width}}  {r.status:<8}  {r.violating:>6} / {r.total}")
        if r.status == VIOLATED:
            for row in r.evidence[:EVIDENCE_SHOWN]:
                lines.append(f"{pad}e.g. {row}")
            if r.fix:
                lines.append(f"{pad}fix: {r.fix}")
        if r.note:
            lines.append(f"{pad}note: {r.note}")
    valid = sum(r.status == VALID for r in results)
    lines.append("")
    lines.append(f"Score: {valid}/{len(results)} rules valid ({score(results):.0%})")
    return "\n".join(lines)


def to_dict(results: list[RuleResult]) -> dict[str, Any]:
    return {
        "score": score(results),
        "rules": [
            {
                "id": r.rule.id,
                "kind": r.rule.kind,
                "target": r.rule.target,
                "side": r.rule.side,
                "status": r.status,
                "violating": r.violating,
                "total": r.total,
                "rate": r.rate,
                "evidence": r.evidence,
                "fix": r.fix,
                "note": r.note,
            }
            for r in results
        ],
    }
