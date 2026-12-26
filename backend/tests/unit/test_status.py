"""Unit tests for the version status boundary rule."""

from __future__ import annotations

from app.graph.models import GraphEdge
from app.graph.status import evaluate_symbol_status


def _edge(
    edge_type: str,
    version: str | None = None,
    target_path: str | None = None,
    symbol_path: str = "pandas.DataFrame.append",
) -> GraphEdge:
    return GraphEdge(
        symbol_id=f"pandas:{symbol_path}",
        symbol_path=symbol_path,
        edge_type=edge_type,  # type: ignore[arg-type]
        version=version,
        target_path=target_path,
        source_url="https://pandas.pydata.org/docs/whatsnew/",
        source_title="What's new",
        evidence="DataFrame.append is deprecated",
        extractor="release_notes",
        confidence=0.95,
    )


def test_removed_takes_precedence_and_boundary_inclusive() -> None:
    edges = [
        _edge("deprecated_in", "1.4"),
        _edge("removed_in", "2.0"),
        _edge("replaced_by", target_path="pandas.concat"),
    ]

    before_dep = evaluate_symbol_status(edges, "1.3.5")
    assert before_dep.status is None
    assert before_dep.upcoming_note is not None
    assert "1.4" in before_dep.upcoming_note

    at_dep = evaluate_symbol_status(edges, "1.4.0")
    assert at_dep.status == "deprecated"
    assert at_dep.since == "1.4"
    assert at_dep.replacement == "pandas.concat"

    between = evaluate_symbol_status(edges, "1.5.3")
    assert between.status == "deprecated"

    at_rem = evaluate_symbol_status(edges, "2.0.0")
    assert at_rem.status == "removed"
    assert at_rem.since == "2.0"
    assert at_rem.replacement == "pandas.concat"

    after_rem = evaluate_symbol_status(edges, "2.2.3")
    assert after_rem.status == "removed"


def test_legacy_status() -> None:
    edges = [
        _edge("legacy_in", "2.0", symbol_path="sqlalchemy.orm.Query.get"),
        _edge(
            "replaced_by",
            target_path="sqlalchemy.orm.Session.get",
            symbol_path="sqlalchemy.orm.Query.get",
        ),
    ]
    before = evaluate_symbol_status(edges, "1.4.54")
    assert before.status is None
    assert before.upcoming_note is not None
    assert "legacy in 2.0" in before.upcoming_note

    at = evaluate_symbol_status(edges, "2.0.0")
    assert at.status == "legacy"
    assert at.since == "2.0"
    assert at.replacement == "sqlalchemy.orm.Session.get"


def test_invalid_version_returns_none() -> None:
    edges = [_edge("deprecated_in", "2.0"), _edge("deprecated_in", None)]
    assert evaluate_symbol_status(edges, "not-a-version").status is None
    assert evaluate_symbol_status([], "2.0.0").status is None
    assert evaluate_symbol_status([_edge("deprecated_in", None)], "2.0.0").status is None
