"""Read-only SQLite symbol graph repository and finding builder."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.analyzer.models import ResolvedSymbol
from app.graph.models import ApiStatus, ConfirmedStatus, EdgeType, GraphEdge
from app.graph.status import evaluate_symbol_status

GRAPH_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    library TEXT NOT NULL,
    version TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    sha256 TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS symbols (
    id TEXT PRIMARY KEY,
    library TEXT NOT NULL,
    path TEXT NOT NULL,
    kind TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS aliases (
    alias_path TEXT NOT NULL,
    symbol_id TEXT NOT NULL,
    PRIMARY KEY (alias_path, symbol_id)
);

CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol_id TEXT NOT NULL,
    type TEXT NOT NULL,
    version TEXT,
    target_path TEXT,
    source_id TEXT NOT NULL,
    evidence TEXT NOT NULL,
    extractor TEXT NOT NULL,
    confidence REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_symbols_lib_path ON symbols(library, path);
CREATE INDEX IF NOT EXISTS idx_aliases_path ON aliases(alias_path);
CREATE INDEX IF NOT EXISTS idx_edges_symbol ON edges(symbol_id);
"""


@dataclass(frozen=True)
class GraphCitation:
    """Verified citation backed directly by a stored source row and edge evidence."""

    title: str
    url: str
    quote: str


@dataclass(frozen=True)
class GraphFinding:
    """Deterministic finding produced strictly by the AST analyzer + symbol graph."""

    line: int
    symbol: str
    status: ApiStatus
    since: str | None
    replacement: str | None
    citations: tuple[GraphCitation, ...]
    underlying_status: ConfirmedStatus | None = None
    upcoming_note: str | None = None


def _row_to_edge(row: sqlite3.Row) -> GraphEdge:
    return GraphEdge(
        symbol_id=str(row["symbol_id"]),
        symbol_path=str(row["symbol_path"]),
        edge_type=str(row["type"]),  # type: ignore[arg-type]
        version=str(row["version"]) if row["version"] is not None else None,
        target_path=str(row["target_path"]) if row["target_path"] is not None else None,
        source_url=str(row["source_url"]),
        source_title=str(row["source_title"]),
        evidence=str(row["evidence"]),
        extractor=str(row["extractor"]),
        confidence=float(row["confidence"]),
    )


_VALID_EDGE_TYPES: frozenset[EdgeType] = frozenset(
    {"deprecated_in", "removed_in", "legacy_in", "replaced_by"}
)


class GraphStore:
    """Read-only SQLite wrapper for querying verified symbol lifecycle facts."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        if not db_path.exists():
            raise FileNotFoundError(f"Graph database not found: {db_path}")
        resolved = db_path.resolve().as_posix()
        self._conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> GraphStore:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def lookup_symbol(self, library: str, symbol_path: str) -> list[GraphEdge]:
        """Return edges for a canonical symbol path or any registered alias."""
        query = """
            SELECT
                e.symbol_id,
                s.path AS symbol_path,
                e.type,
                e.version,
                e.target_path,
                src.url AS source_url,
                src.title AS source_title,
                e.evidence,
                e.extractor,
                e.confidence
            FROM symbols s
            JOIN edges e ON e.symbol_id = s.id
            JOIN sources src ON src.id = e.source_id
            WHERE s.library = ? AND (
                s.path = ?
                OR s.id IN (SELECT symbol_id FROM aliases WHERE alias_path = ?)
            )
            ORDER BY e.confidence DESC, e.id ASC
        """
        rows = self._conn.execute(query, (library, symbol_path, symbol_path)).fetchall()
        return [_row_to_edge(r) for r in rows if str(r["type"]) in _VALID_EDGE_TYPES]

    def lookup_possible_methods(
        self,
        library: str,
        method_name: str,
    ) -> dict[str, list[GraphEdge]]:
        """Find library method/attribute symbols ending with ``.<method_name>``."""
        suffix = f"%.{method_name}"
        query = """
            SELECT
                e.symbol_id,
                s.path AS symbol_path,
                e.type,
                e.version,
                e.target_path,
                src.url AS source_url,
                src.title AS source_title,
                e.evidence,
                e.extractor,
                e.confidence
            FROM symbols s
            JOIN edges e ON e.symbol_id = s.id
            JOIN sources src ON src.id = e.source_id
            WHERE s.library = ?
              AND s.kind IN ('method', 'attribute', 'function')
              AND s.path LIKE ?
            ORDER BY e.confidence DESC, e.id ASC
        """
        rows = self._conn.execute(query, (library, suffix)).fetchall()
        grouped: dict[str, list[GraphEdge]] = {}
        for row in rows:
            if str(row["type"]) not in _VALID_EDGE_TYPES:
                continue
            edge = _row_to_edge(row)
            if edge.symbol_path.rsplit(".", 1)[-1] != method_name:
                continue
            grouped.setdefault(edge.symbol_path, []).append(edge)
        return grouped

    def check_symbols(
        self,
        symbols: Sequence[ResolvedSymbol],
        library: str,
        target_version: str,
    ) -> tuple[list[GraphFinding], list[str]]:
        """Evaluate analyzed symbols against the graph for ``library`` at ``target_version``."""
        findings: list[GraphFinding] = []
        notes: list[str] = []
        seen_confirmed: set[tuple[int, str]] = set()
        seen_possible: set[tuple[int, str]] = set()
        seen_notes: set[str] = set()

        for sym in symbols:
            if sym.confidence == "confirmed":
                if not sym.symbol_path.startswith(f"{library}."):
                    continue
                edges = self.lookup_symbol(library, sym.symbol_path)
                if not edges:
                    continue
                evaluation = evaluate_symbol_status(edges, target_version)
                if evaluation.status is None:
                    if evaluation.upcoming_note:
                        note = f"{edges[0].symbol_path}: {evaluation.upcoming_note}"
                        if note not in seen_notes:
                            seen_notes.add(note)
                            notes.append(note)
                    continue
                canonical = edges[0].symbol_path
                key = (sym.line, canonical)
                if key in seen_confirmed:
                    continue
                seen_confirmed.add(key)
                findings.append(
                    _build_finding(
                        line=sym.line,
                        symbol=canonical,
                        status=evaluation.status,
                        since=evaluation.since,
                        replacement=evaluation.replacement,
                        edges=evaluation.edges,
                    )
                )
            else:
                matches = self.lookup_possible_methods(library, sym.symbol_path)
                for canonical, edges in matches.items():
                    evaluation = evaluate_symbol_status(edges, target_version)
                    if evaluation.status is None:
                        continue
                    key = (sym.line, canonical)
                    if key in seen_confirmed or key in seen_possible:
                        continue
                    seen_possible.add(key)
                    findings.append(
                        _build_finding(
                            line=sym.line,
                            symbol=canonical,
                            status="possible",
                            since=evaluation.since,
                            replacement=evaluation.replacement,
                            edges=evaluation.edges,
                            underlying_status=evaluation.status,
                        )
                    )

        findings.sort(key=lambda f: (f.line, f.status == "possible", f.symbol))
        return findings, notes

    def list_known_urls(self, library: str | None = None) -> set[str]:
        """Return official source URLs stored in the graph for citation verification."""
        if library is None:
            rows = self._conn.execute("SELECT DISTINCT url FROM sources").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT DISTINCT url FROM sources WHERE library = ?",
                (library,),
            ).fetchall()
        return {str(r["url"]) for r in rows}


def _build_finding(
    *,
    line: int,
    symbol: str,
    status: ApiStatus,
    since: str | None,
    replacement: str | None,
    edges: Sequence[GraphEdge],
    underlying_status: ConfirmedStatus | None = None,
) -> GraphFinding:
    citations: list[GraphCitation] = []
    seen_citations: set[tuple[str, str]] = set()
    for edge in edges:
        key = (edge.source_url, edge.evidence)
        if key in seen_citations:
            continue
        seen_citations.add(key)
        citations.append(
            GraphCitation(
                title=edge.source_title,
                url=edge.source_url,
                quote=edge.evidence,
            )
        )
    return GraphFinding(
        line=line,
        symbol=symbol,
        status=status,
        since=since,
        replacement=replacement,
        citations=tuple(citations),
        underlying_status=underlying_status,
    )


def create_graph_schema(conn: sqlite3.Connection) -> None:
    """Initialize graph schema tables and indexes on a writable ingestion connection."""
    conn.executescript(GRAPH_SCHEMA_SQL)


SeverityFilter = Literal["removed", "deprecated", "legacy"]
