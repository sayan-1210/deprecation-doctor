"""Merge extracted facts and verified overrides into data/graph.db atomically."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import yaml

from app.graph.store import create_graph_schema
from ingest.extractors.release_notes import SourceDocument, verify_evidence_substring
from ingest.extractors.source_markers import ExtractedFact

_ALLOWED_EDGE_TYPES = frozenset({"deprecated_in", "removed_in", "legacy_in", "replaced_by"})


def load_overrides(
    overrides_path: Path,
    source_texts_by_url: dict[str, str],
) -> tuple[list[tuple[ExtractedFact, str, str]], list[dict[str, str]]]:
    """Load data/overrides.yaml and verify every quote against cached official docs when present.

    Returns ``(verified_entries, review_items)``.
    Each verified entry is ``(fact, source_url, source_title)``.
    """
    if not overrides_path.exists():
        return [], []
    raw = yaml.safe_load(overrides_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return [], []

    verified: list[tuple[ExtractedFact, str, str]] = []
    rejected: list[dict[str, str]] = []

    for item in raw.get("overrides", []):
        if not isinstance(item, dict):
            continue
        library = str(item.get("library", ""))
        symbol_path = str(item.get("symbol", ""))
        kind = str(item.get("kind", "method"))
        source_url = str(item.get("source_url", ""))
        source_title = str(item.get("source_title", ""))
        quote = str(item.get("quote", "")).strip()
        replacement = item.get("replacement")

        if not (library and symbol_path and source_url and quote):
            rejected.append(
                {
                    "library": library,
                    "symbol": symbol_path,
                    "reason": "Missing required override fields",
                }
            )
            continue

        cached_text = source_texts_by_url.get(source_url)
        if cached_text is not None and not verify_evidence_substring(quote, cached_text):
            rejected.append(
                {
                    "library": library,
                    "symbol": symbol_path,
                    "source_url": source_url,
                    "reason": "Override quote not found verbatim in fetched source doc",
                }
            )
            continue

        for field_name, edge_type in (
            ("deprecated_in", "deprecated_in"),
            ("removed_in", "removed_in"),
            ("legacy_in", "legacy_in"),
        ):
            ver = item.get(field_name)
            if ver is not None:
                verified.append(
                    (
                        ExtractedFact(
                            library=library,
                            symbol_path=symbol_path,
                            kind=kind,
                            edge_type=edge_type,
                            version=str(ver),
                            target_path=None,
                            evidence=quote,
                            extractor="override",
                            confidence=1.0,
                        ),
                        source_url,
                        source_title,
                    )
                )

        if replacement:
            verified.append(
                (
                    ExtractedFact(
                        library=library,
                        symbol_path=symbol_path,
                        kind=kind,
                        edge_type="replaced_by",
                        version=None,
                        target_path=str(replacement),
                        evidence=quote,
                        extractor="override",
                        confidence=1.0,
                    ),
                    source_url,
                    source_title,
                )
            )

    return verified, rejected


def build_graph_db(
    *,
    output_path: Path,
    sources: list[SourceDocument],
    override_entries: list[tuple[ExtractedFact, str, str]],
    extracted_facts: list[tuple[ExtractedFact, str, str]],
    aliases: list[tuple[str, str, str]],
    review_queue_path: Path,
    extra_review_items: list[dict[str, str]] | None = None,
) -> dict[str, dict[str, int]]:
    """Atomically write data/graph.db with deterministic merged facts."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".db.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    now_iso = datetime.now(UTC).isoformat()
    conn = sqlite3.connect(str(tmp_path))
    review_items: list[dict[str, str]] = list(extra_review_items or [])
    counts: dict[str, dict[str, int]] = {}

    try:
        create_graph_schema(conn)
        source_id_by_url: dict[str, str] = {}

        for src in sources:
            conn.execute(
                """
                INSERT OR REPLACE INTO sources
                (id, library, version, url, title, retrieved_at, sha256)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (src.source_id, src.library, src.version, src.url, src.title, now_iso, src.sha256),
            )
            source_id_by_url[src.url] = src.source_id

        def _ensure_source(library: str, url: str, title: str) -> str:
            if url in source_id_by_url:
                return source_id_by_url[url]
            sid = f"{library}:{hashlib.sha256(url.encode('utf-8')).hexdigest()[:16]}"
            sha = hashlib.sha256(url.encode("utf-8")).hexdigest()
            conn.execute(
                """
                INSERT OR IGNORE INTO sources
                (id, library, version, url, title, retrieved_at, sha256)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, library, "official", url, title or url, now_iso, sha),
            )
            source_id_by_url[url] = sid
            return sid

        # Track (library, symbol_path, edge_type) overridden by verified overrides.
        overridden_keys: set[tuple[str, str, str]] = set()
        inserted_edges: set[tuple[str, str, str | None, str | None, str]] = set()

        def _insert_entry(fact: ExtractedFact, url: str, title: str) -> None:
            if fact.edge_type not in _ALLOWED_EDGE_TYPES:
                return
            symbol_id = f"{fact.library}:{fact.symbol_path}"
            conn.execute(
                "INSERT OR IGNORE INTO symbols (id, library, path, kind) VALUES (?, ?, ?, ?)",
                (symbol_id, fact.library, fact.symbol_path, fact.kind),
            )
            edge_dedupe = (symbol_id, fact.edge_type, fact.version, fact.target_path, fact.evidence)
            if edge_dedupe in inserted_edges:
                return
            inserted_edges.add(edge_dedupe)
            sid = _ensure_source(fact.library, url, title)
            conn.execute(
                """
                INSERT INTO edges
                (symbol_id, type, version, target_path, source_id, evidence, extractor, confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    symbol_id,
                    fact.edge_type,
                    fact.version,
                    fact.target_path,
                    sid,
                    fact.evidence,
                    fact.extractor,
                    fact.confidence,
                ),
            )
            lib_stats = counts.setdefault(fact.library, {"symbols": 0, "edges": 0})
            lib_stats["edges"] += 1

        # 1. Insert verified manual overrides first (highest authority).
        for fact, url, title in override_entries:
            _insert_entry(fact, url, title)
            overridden_keys.add((fact.library, fact.symbol_path, fact.edge_type))

        # 2. Insert automated extractor facts, sending low-confidence/conflicts to review queue.
        for fact, url, title in extracted_facts:
            if fact.confidence < 0.78:
                review_items.append(
                    {
                        "library": fact.library,
                        "symbol": fact.symbol_path,
                        "edge_type": fact.edge_type,
                        "version": fact.version or "",
                        "extractor": fact.extractor,
                        "confidence": str(fact.confidence),
                        "reason": "Low confidence automatic extraction",
                    }
                )
                continue
            if (fact.library, fact.symbol_path, fact.edge_type) in overridden_keys:
                continue
            _insert_entry(fact, url, title)

        # 3. Insert public re-export aliases.
        for library, alias_path, canonical_path in aliases:
            symbol_id = f"{library}:{canonical_path}"
            exists = conn.execute("SELECT 1 FROM symbols WHERE id = ?", (symbol_id,)).fetchone()
            if exists:
                conn.execute(
                    "INSERT OR IGNORE INTO aliases (alias_path, symbol_id) VALUES (?, ?)",
                    (alias_path, symbol_id),
                )

        # Count distinct symbols per library.
        for row in conn.execute("SELECT library, COUNT(*) FROM symbols GROUP BY library"):
            lib = str(row[0])
            counts.setdefault(lib, {"symbols": 0, "edges": 0})["symbols"] = int(row[1])

        conn.commit()
    finally:
        conn.close()

    tmp_path.replace(output_path)

    review_queue_path.parent.mkdir(parents=True, exist_ok=True)
    review_queue_path.write_text(
        json.dumps({"items": review_items}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return counts
