"""Offline retrieval index builder: chunks -> Gemini embeddings -> SQLite FTS5 + BLOBs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from app.retrieval.embeddings import (
    DEFAULT_EMBEDDING_DIM,
    Embedder,
    GeminiEmbedder,
    pack_vector,
)
from app.retrieval.store import create_retrieval_schema
from ingest.config import LIBRARY_SPECS
from ingest.extractors.release_notes import DocChunk, chunk_markdown, fetch_official_doc

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
DOWNLOADS_DIR = ROOT_DIR / "downloads"


def _load_dotenv_if_present() -> None:
    env_file = ROOT_DIR / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _embed_with_cache(
    chunks: list[DocChunk],
    embedder: Embedder,
    cache_dir: Path,
    *,
    batch_size: int = 10,
    pause_seconds: float = 0.0,
) -> list[bytes]:
    """Embed chunks with per-batch disk caching so interrupted runs resume cleanly."""
    import time

    cache_dir.mkdir(parents=True, exist_ok=True)
    model_slug = embedder.model_name.replace("/", "_")
    packed: list[bytes | None] = [None] * len(chunks)
    missing_indices: list[int] = []
    missing_texts: list[str] = []
    missing_cache_files: list[Path] = []

    for i, chunk in enumerate(chunks):
        embed_input = f"{chunk.title} — {chunk.heading}\n{chunk.text}"
        text_hash = hashlib.sha256(embed_input.encode("utf-8")).hexdigest()[:24]
        cfile = cache_dir / f"{model_slug}_{embedder.dim}_{text_hash}.bin"
        if cfile.exists():
            packed[i] = cfile.read_bytes()
        else:
            missing_indices.append(i)
            missing_texts.append(embed_input)
            missing_cache_files.append(cfile)

    if missing_texts:
        cached_count = len(chunks) - len(missing_texts)
        print(f"    embedding {len(missing_texts)} new chunks (cached: {cached_count})...")
        for start in range(0, len(missing_texts), batch_size):
            b_idx = missing_indices[start : start + batch_size]
            b_txt = missing_texts[start : start + batch_size]
            b_files = missing_cache_files[start : start + batch_size]
            for retry in range(4):
                try:
                    vectors = embedder.embed_texts(b_txt)
                    break
                except Exception as exc:
                    if retry >= 3 or "429" not in str(exc):
                        raise
                    print("    rate-limited (429); sleeping 62s before resuming batch...")
                    time.sleep(62.0)
            for idx, cfile, vec in zip(b_idx, b_files, vectors, strict=True):
                blob = pack_vector(vec)
                cfile.write_bytes(blob)
                packed[idx] = blob
            done = min(start + batch_size, len(missing_texts))
            print(f"    saved {done}/{len(missing_texts)} embeddings to cache", flush=True)
            if pause_seconds > 0 and done < len(missing_texts):
                time.sleep(pause_seconds)

    return [b for b in packed if b is not None]


def build_retrieval_db(
    *,
    output_path: Path,
    chunks: list[DocChunk],
    embedder: Embedder,
    cache_dir: Path,
    pause_seconds: float = 0.0,
) -> int:
    """Build ``data/retrieval.db`` atomically with FTS5 BM25 + L2-normalized float32 BLOBs."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".db.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    blobs = _embed_with_cache(chunks, embedder, cache_dir, pause_seconds=pause_seconds)
    conn = sqlite3.connect(str(tmp_path))
    try:
        create_retrieval_schema(conn)
        for chunk, blob in zip(chunks, blobs, strict=True):
            conn.execute(
                """
                INSERT INTO chunks
                (id, library, version, url, title, heading, symbol_paths, text,
                 embedding_model, dim, embedding)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk.chunk_id,
                    chunk.library,
                    chunk.version,
                    chunk.url,
                    chunk.title,
                    chunk.heading,
                    json.dumps(chunk.symbol_paths),
                    chunk.text,
                    embedder.model_name,
                    embedder.dim,
                    blob,
                ),
            )
        meta_items = {
            "embedding_model": embedder.model_name,
            "dim": str(embedder.dim),
            "chunk_count": str(len(chunks)),
            "built_at": datetime.now(UTC).isoformat(),
        }
        for key, value in meta_items.items():
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (key, value),
            )
        conn.commit()
        conn.execute("VACUUM")
    finally:
        conn.close()

    tmp_path.replace(output_path)
    return len(chunks)


def main(argv: Sequence[str] | None = None) -> int:
    _load_dotenv_if_present()
    parser = argparse.ArgumentParser(description="Build SQLite FTS5 + NumPy retrieval index.")
    parser.add_argument(
        "--libraries",
        nargs="+",
        default=list(LIBRARY_SPECS.keys()),
        choices=list(LIBRARY_SPECS.keys()),
    )
    parser.add_argument("--dim", type=int, default=DEFAULT_EMBEDDING_DIM)
    parser.add_argument(
        "--output",
        type=Path,
        default=DATA_DIR / "retrieval.db",
    )
    args = parser.parse_args(argv)

    api_key = os.getenv("GEMINI_API_KEY", "")
    model_name = os.getenv("EMBEDDING_MODEL", "gemini-embedding-2")
    embedder = GeminiEmbedder(api_key=api_key, model_name=model_name, dim=args.dim)

    docs_cache = DOWNLOADS_DIR / "docs_cache"
    all_chunks: list[DocChunk] = []
    for lib_name in args.libraries:
        spec = LIBRARY_SPECS[lib_name]
        for doc_spec in spec.docs:
            doc = fetch_official_doc(
                library=lib_name,
                version=doc_spec.version,
                url=doc_spec.url,
                title=doc_spec.title,
                cache_dir=docs_cache,
            )
            chunks = chunk_markdown(doc)
            print(
                f"    {lib_name} ({doc_spec.version}): {len(chunks)} chunks from {doc_spec.title}"
            )
            all_chunks.extend(chunks)

    count = build_retrieval_db(
        output_path=args.output,
        chunks=all_chunks,
        embedder=embedder,
        cache_dir=DOWNLOADS_DIR / "embeddings_cache",
        pause_seconds=12.0,
    )
    size_kb = args.output.stat().st_size / 1024
    print(f"==> Built {args.output} ({count} chunks, {size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
