"""Version boundary status rule for symbol lifecycle edges."""

from __future__ import annotations

from collections.abc import Sequence

from packaging.version import InvalidVersion, Version

from app.graph.models import ConfirmedStatus, GraphEdge, StatusEvaluation


def _parse_version(raw: str | None) -> Version | None:
    if not raw:
        return None
    try:
        return Version(raw.strip())
    except InvalidVersion:
        return None


def _earliest_edge(edges: Sequence[GraphEdge], edge_type: str) -> tuple[Version, GraphEdge] | None:
    parsed: list[tuple[Version, GraphEdge]] = []
    for edge in edges:
        if edge.edge_type != edge_type:
            continue
        ver = _parse_version(edge.version)
        if ver is not None:
            parsed.append((ver, edge))
    if not parsed:
        return None
    parsed.sort(key=lambda item: item[0])
    return parsed[0]


def _pick_replacement(edges: Sequence[GraphEdge]) -> str | None:
    replacements = [e for e in edges if e.edge_type == "replaced_by" and e.target_path]
    if not replacements:
        return None
    replacements.sort(key=lambda e: e.confidence, reverse=True)
    return replacements[0].target_path


def evaluate_symbol_status(
    edges: Sequence[GraphEdge],
    target_version: str,
) -> StatusEvaluation:
    """Evaluate symbol status at ``target_version`` according to docs/ARCHITECTURE.md.

    Priority order:
    1. removed_in <= V -> removed
    2. deprecated_in <= V -> deprecated
    3. legacy_in <= V -> legacy
    4. Otherwise no finding; attach an informational note if a future change exists.
    """
    target = _parse_version(target_version)
    if target is None or not edges:
        return StatusEvaluation(status=None)

    replacement = _pick_replacement(edges)

    checks: tuple[tuple[str, ConfirmedStatus], ...] = (
        ("removed_in", "removed"),
        ("deprecated_in", "deprecated"),
        ("legacy_in", "legacy"),
    )

    upcoming: list[tuple[Version, ConfirmedStatus]] = []
    for edge_type, status_label in checks:
        earliest = _earliest_edge(edges, edge_type)
        if earliest is None:
            continue
        ver, edge = earliest
        if ver <= target:
            evidence_edges = tuple(
                e
                for e in edges
                if e.edge_type in {edge_type, "replaced_by"}
                and (e.edge_type == "replaced_by" or e.version == edge.version)
            )
            return StatusEvaluation(
                status=status_label,
                since=edge.version,
                replacement=replacement,
                edges=evidence_edges,
            )
        upcoming.append((ver, status_label))

    upcoming_note: str | None = None
    if upcoming:
        upcoming.sort(key=lambda item: item[0])
        next_ver, next_status = upcoming[0]
        upcoming_note = f"Note: {next_status} in {next_ver} (after target {target_version})."

    return StatusEvaluation(status=None, replacement=replacement, upcoming_note=upcoming_note)
