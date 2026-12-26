"""Data models for the symbol graph and evaluated API status."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

EdgeType = Literal["deprecated_in", "removed_in", "legacy_in", "replaced_by"]
ApiStatus = Literal["removed", "deprecated", "legacy", "possible"]
ConfirmedStatus = Literal["removed", "deprecated", "legacy"]


@dataclass(frozen=True)
class GraphEdge:
    """A lifecycle fact edge stored in data/graph.db."""

    symbol_id: str
    symbol_path: str
    edge_type: EdgeType
    version: str | None
    target_path: str | None
    source_url: str
    source_title: str
    evidence: str
    extractor: str
    confidence: float


@dataclass(frozen=True)
class StatusEvaluation:
    """Result of applying the version status rule to a symbol's edges."""

    status: ConfirmedStatus | None
    since: str | None = None
    replacement: str | None = None
    edges: tuple[GraphEdge, ...] = ()
    upcoming_note: str | None = None
