"""Read-only SQLite FTS5 + NumPy hybrid retrieval store with RRF fusion."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from packaging.version import InvalidVersion, Version

from app.retrieval.embeddings import l2_normalize

RETRIEVAL_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    rowid INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT UNIQUE NOT NULL,
    library TEXT NOT NULL,
    version TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    heading TEXT NOT NULL,
    symbol_paths TEXT NOT NULL,
    text TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    dim INTEGER NOT NULL,
    embedding BLOB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chunks_lib_ver ON chunks(library, version);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    title,
    heading,
    symbol_paths,
    text,
    content='chunks',
    content_rowid='rowid',
    tokenize='porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, title, heading, symbol_paths, text)
    VALUES (new.rowid, new.title, new.heading, new.symbol_paths, new.text);
END;

CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, title, heading, symbol_paths, text)
    VALUES ('delete', old.rowid, old.title, old.heading, old.symbol_paths, old.text);
END;
"""

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
_FTS_RESERVED = frozenset({"and", "or", "not", "near"})
_MAX_VECTOR_CACHE_SLICES = 8


@dataclass(frozen=True)
class RetrievedChunk:
    """A single document chunk returned by BM25, dense, or hybrid retrieval."""

    chunk_id: str
    library: str
    version: str
    url: str
    title: str
    heading: str
    symbol_paths: tuple[str, ...]
    text: str
    score: float


def sanitize_fts_query(raw_query: str) -> str:
    """Convert arbitrary user text into a safe FTS5 MATCH expression."""
    tokens: list[str] = []
    seen: set[str] = set()
    for match in _TOKEN_RE.findall(raw_query):
        low = match.lower()
        if len(low) < 2 or low in _FTS_RESERVED or low in seen:
            continue
        seen.add(low)
        tokens.append(f'"{match}"')
        if len(tokens) >= 24:
            break
    return " OR ".join(tokens)


def _eligible_versions(available: list[str], target_version: str) -> list[str]:
    """Return doc versions compatible with ``target_version`` (<= target)."""
    try:
        target = Version(target_version)
    except InvalidVersion:
        return available

    eligible: list[str] = []
    for raw in available:
        try:
            ver = Version(raw)
        except InvalidVersion:
            eligible.append(raw)
            continue
        if ver <= target:
            eligible.append(raw)
    return eligible if eligible else available


class _VectorSlice:
    """Compact matrix holding L2-normalized float32 embeddings for one slice."""

    def __init__(self, rowids: list[int], matrix: np.ndarray) -> None:
        self.rowids = rowids
        self.matrix = matrix  # shape: (n, dim), dtype: float32


class RetrievalStore:
    """Read-only SQLite retrieval store using FTS5 BM25 + NumPy cosine + RRF fusion."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        if not db_path.exists():
            raise FileNotFoundError(f"Retrieval database not found: {db_path}")
        resolved = db_path.resolve().as_posix()
        self._conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._vector_cache: OrderedDict[tuple[str, tuple[str, ...]], _VectorSlice] = OrderedDict()
        self._versions_by_lib: dict[str, list[str]] = {}

    def close(self) -> None:
        self._conn.close()
        self._vector_cache.clear()

    def __enter__(self) -> RetrievalStore:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def get_meta(self) -> dict[str, str]:
        rows = self._conn.execute("SELECT key, value FROM meta").fetchall()
        return {str(r["key"]): str(r["value"]) for r in rows}

    def _get_eligible_versions(self, library: str, target_version: str) -> list[str]:
        if library not in self._versions_by_lib:
            rows = self._conn.execute(
                "SELECT DISTINCT version FROM chunks WHERE library = ?",
                (library,),
            ).fetchall()
            self._versions_by_lib[library] = sorted(str(r["version"]) for r in rows)
        return _eligible_versions(self._versions_by_lib[library], target_version)

    def _load_chunks_by_rowids(self, rowids: list[int]) -> dict[int, sqlite3.Row]:
        if not rowids:
            return {}
        sql = (
            "SELECT rowid, id, library, version, url, title, heading, symbol_paths, text "
            "FROM chunks WHERE rowid IN (SELECT value FROM json_each(?))"
        )
        rows = self._conn.execute(sql, (json.dumps(rowids),)).fetchall()
        return {int(r["rowid"]): r for r in rows}

    def _load_vector_slice(self, library: str, versions: list[str]) -> _VectorSlice:
        cache_key = (library, tuple(versions))
        cached = self._vector_cache.get(cache_key)
        if cached is not None:
            self._vector_cache.move_to_end(cache_key)
            return cached

        sql = (
            "SELECT rowid, dim, embedding FROM chunks "
            "WHERE library = ? AND version IN (SELECT value FROM json_each(?)) "
            "ORDER BY rowid ASC"
        )
        rows = self._conn.execute(sql, (library, json.dumps(versions))).fetchall()
        if not rows:
            empty = _VectorSlice([], np.zeros((0, 0), dtype=np.float32))
            self._vector_cache[cache_key] = empty
            return empty

        dim = int(rows[0]["dim"])
        rowids: list[int] = []
        vecs: list[np.ndarray] = []
        for row in rows:
            blob = bytes(row["embedding"])
            arr = np.frombuffer(blob, dtype="<f4")
            if arr.shape[0] != dim:
                continue
            rowids.append(int(row["rowid"]))
            vecs.append(arr)

        matrix = (
            np.vstack(vecs).astype(np.float32, copy=False)
            if vecs
            else np.zeros((0, dim), dtype=np.float32)
        )
        vslice = _VectorSlice(rowids, matrix)
        self._vector_cache[cache_key] = vslice
        while len(self._vector_cache) > _MAX_VECTOR_CACHE_SLICES:
            self._vector_cache.popitem(last=False)
        return vslice

    def search_bm25(
        self,
        query: str,
        library: str,
        version: str,
        *,
        top_k: int = 10,
    ) -> list[RetrievedChunk]:
        """Keyword search via SQLite FTS5 BM25 filtered by library and version."""
        fts_query = sanitize_fts_query(query)
        if not fts_query:
            return []
        versions = self._get_eligible_versions(library, version)
        if not versions:
            return []
        sql = (
            "SELECT c.rowid, c.id, c.library, c.version, c.url, c.title, c.heading, "
            "c.symbol_paths, c.text, bm25(chunks_fts) AS rank "
            "FROM chunks_fts "
            "JOIN chunks c ON c.rowid = chunks_fts.rowid "
            "WHERE chunks_fts MATCH ? AND c.library = ? "
            "AND c.version IN (SELECT value FROM json_each(?)) "
            "ORDER BY rank ASC "
            "LIMIT ?"
        )
        rows = self._conn.execute(sql, (fts_query, library, json.dumps(versions), top_k)).fetchall()
        results: list[RetrievedChunk] = []
        for r in rows:
            # SQLite bm25() returns negative scores where more negative is better.
            score = -float(r["rank"])
            results.append(_row_to_chunk(r, score))
        return results

    def search_dense(
        self,
        query_vector: np.ndarray,
        library: str,
        version: str,
        *,
        top_k: int = 10,
    ) -> list[RetrievedChunk]:
        """Dense vector cosine similarity via NumPy matrix-vector dot product."""
        versions = self._get_eligible_versions(library, version)
        if not versions:
            return []
        vslice = self._load_vector_slice(library, versions)
        if vslice.matrix.shape[0] == 0:
            return []
        q = l2_normalize(query_vector)
        if q.shape[0] != vslice.matrix.shape[1]:
            raise ValueError(
                f"Query vector dim ({q.shape[0]}) does not match "
                f"index dim ({vslice.matrix.shape[1]})."
            )
        scores = vslice.matrix @ q
        k = min(top_k, scores.shape[0])
        top_indices = np.argpartition(scores, -k)[-k:]
        top_indices = top_indices[np.argsort(scores[top_indices])[::-1]]

        chosen_rowids = [vslice.rowids[int(i)] for i in top_indices]
        by_id = self._load_chunks_by_rowids(chosen_rowids)
        results: list[RetrievedChunk] = []
        for idx in top_indices:
            rid = vslice.rowids[int(idx)]
            row = by_id.get(rid)
            if row is not None:
                results.append(_row_to_chunk(row, float(scores[int(idx)])))
        return results

    def search_hybrid(
        self,
        query: str,
        query_vector: np.ndarray | None,
        library: str,
        version: str,
        *,
        top_k: int = 5,
        exact_symbol: str | None = None,
        rrf_k: int = 60,
        candidate_k: int = 20,
    ) -> list[RetrievedChunk]:
        """Combine BM25 and dense cosine similarity using Reciprocal Rank Fusion (RRF)."""
        bm25_hits = self.search_bm25(query, library, version, top_k=candidate_k)
        dense_hits = (
            self.search_dense(query_vector, library, version, top_k=candidate_k)
            if query_vector is not None
            else []
        )

        rrf_scores: dict[str, float] = {}
        chunk_by_id: dict[str, RetrievedChunk] = {}

        for rank, hit in enumerate(bm25_hits, start=1):
            rrf_scores[hit.chunk_id] = rrf_scores.get(hit.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
            chunk_by_id[hit.chunk_id] = hit

        for rank, hit in enumerate(dense_hits, start=1):
            rrf_scores[hit.chunk_id] = rrf_scores.get(hit.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
            chunk_by_id[hit.chunk_id] = hit

        if exact_symbol:
            norm_sym = exact_symbol.strip().lower()
            short_sym = norm_sym.rsplit(".", 1)[-1]
            for cid, chunk in chunk_by_id.items():
                paths_lower = [p.lower() for p in chunk.symbol_paths]
                if norm_sym in paths_lower or any(p.endswith(f".{short_sym}") for p in paths_lower):
                    rrf_scores[cid] += 0.03

        ranked = sorted(rrf_scores.items(), key=lambda item: item[1], reverse=True)[:top_k]
        return [
            RetrievedChunk(
                chunk_id=chunk_by_id[cid].chunk_id,
                library=chunk_by_id[cid].library,
                version=chunk_by_id[cid].version,
                url=chunk_by_id[cid].url,
                title=chunk_by_id[cid].title,
                heading=chunk_by_id[cid].heading,
                symbol_paths=chunk_by_id[cid].symbol_paths,
                text=chunk_by_id[cid].text,
                score=score,
            )
            for cid, score in ranked
        ]

    def list_known_urls(self, library: str | None = None) -> set[str]:
        if library is None:
            rows = self._conn.execute("SELECT DISTINCT url FROM chunks").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT DISTINCT url FROM chunks WHERE library = ?",
                (library,),
            ).fetchall()
        return {str(r["url"]) for r in rows}


def _row_to_chunk(row: sqlite3.Row, score: float) -> RetrievedChunk:
    paths = json.loads(str(row["symbol_paths"]))
    return RetrievedChunk(
        chunk_id=str(row["id"]),
        library=str(row["library"]),
        version=str(row["version"]),
        url=str(row["url"]),
        title=str(row["title"]),
        heading=str(row["heading"]),
        symbol_paths=tuple(str(p) for p in paths),
        text=str(row["text"]),
        score=score,
    )


def create_retrieval_schema(conn: sqlite3.Connection) -> None:
    """Initialize retrieval SQLite schema including FTS5 virtual table and triggers."""
    conn.executescript(RETRIEVAL_SCHEMA_SQL)
