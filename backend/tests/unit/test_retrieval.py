"""Unit tests for SQLite FTS5 + NumPy hybrid retrieval and RRF fusion."""

from __future__ import annotations

from pathlib import Path

import pytest
from ingest.extractors.release_notes import DocChunk
from ingest.indexer import build_retrieval_db

from app.retrieval.embeddings import FakeEmbedder, l2_normalize, pack_vector, unpack_vector
from app.retrieval.store import RetrievalStore, sanitize_fts_query


def _sample_chunks() -> list[DocChunk]:
    return [
        DocChunk(
            chunk_id="pyd_1",
            library="pydantic",
            version="2.0",
            url="https://pydantic.dev/docs/validation/latest/get-started/migration/",
            title="Pydantic V2 Migration Guide",
            heading="Changes to BaseModel",
            symbol_paths=["pydantic.BaseModel.dict", "pydantic.BaseModel.model_dump"],
            text="In Pydantic V2, dict() is deprecated and replaced by model_dump().",
        ),
        DocChunk(
            chunk_id="pyd_2",
            library="pydantic",
            version="2.0",
            url="https://pydantic.dev/docs/validation/latest/get-started/migration/",
            title="Pydantic V2 Migration Guide",
            heading="Changes to validators",
            symbol_paths=["pydantic.validator", "pydantic.field_validator"],
            text="The @validator decorator has been deprecated; replace it with @field_validator.",
        ),
        DocChunk(
            chunk_id="pd_1",
            library="pandas",
            version="2.0",
            url="https://pandas.pydata.org/docs/whatsnew/v2.0.0.html",
            title="Pandas 2.0.0 What's New",
            heading="Removals",
            symbol_paths=["pandas.DataFrame.append", "pandas.concat"],
            text="DataFrame.append was removed in pandas 2.0. Use pandas.concat instead.",
        ),
    ]


def test_pack_unpack_and_sanitize_fts() -> None:
    vec = [3.0, 4.0]
    normed = l2_normalize(vec)
    assert abs(float(normed[0]) - 0.6) < 1e-5
    restored = unpack_vector(pack_vector(vec))
    assert restored.shape == (2,)
    assert abs(float(restored[1]) - 0.8) < 1e-5

    # Hostile FTS5 syntax cannot leak operators or quotes.
    q = sanitize_fts_query('dict() OR "DROP TABLE" AND NOT NEAR* (model_dump)')
    assert "DROP" in q
    assert '"' in q
    assert " NOT " not in q
    assert sanitize_fts_query("!!!") == ""


def test_hybrid_retrieval_filters_and_boosts(tmp_path: Path) -> None:
    db_path = tmp_path / "retrieval.db"
    embedder = FakeEmbedder(dim=32)
    count = build_retrieval_db(
        output_path=db_path,
        chunks=_sample_chunks(),
        embedder=embedder,
        cache_dir=tmp_path / "cache",
    )
    assert count == 3

    with RetrievalStore(db_path) as store:
        meta = store.get_meta()
        assert meta["embedding_model"] == "fake-hash-embedder"
        assert meta["chunk_count"] == "3"

        q_vec = embedder.embed_query("dict deprecated model_dump")
        bm25 = store.search_bm25("dict model_dump", "pydantic", "2.10.6", top_k=5)
        assert bm25[0].chunk_id == "pyd_1"

        dense = store.search_dense(q_vec, "pydantic", "2.10.6", top_k=5)
        assert len(dense) == 2
        assert all(c.library == "pydantic" for c in dense)

        hybrid = store.search_hybrid(
            "dict deprecated",
            q_vec,
            "pydantic",
            "2.10.6",
            top_k=5,
            exact_symbol="pydantic.BaseModel.dict",
        )
        assert hybrid[0].chunk_id == "pyd_1"
        assert all(c.library == "pydantic" for c in hybrid)

        # Pandas chunks never leak into pydantic queries.
        pd_hits = store.search_hybrid("append concat", None, "pandas", "2.2.3", top_k=5)
        assert len(pd_hits) == 1
        assert pd_hits[0].chunk_id == "pd_1"

        # Known URLs.
        assert "https://pydantic.dev/docs/validation/latest/get-started/migration/" in (
            store.list_known_urls("pydantic")
        )

        # Dimension mismatch raises clearly.
        with pytest.raises(ValueError, match="dim"):
            store.search_dense(l2_normalize([1.0, 2.0]), "pydantic", "2.10.6")
