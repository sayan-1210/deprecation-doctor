"""Offline ingestion CLI: builds data/graph.db, data/manifest.json, and review queue."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from ingest.config import KNOWN_ALIASES, LIBRARY_SPECS
from ingest.downloader import (
    download_wheel,
    list_minor_line_versions,
    safe_extract_wheel,
    select_wheel_metadata,
)
from ingest.extractors.api_diff import diff_package_versions
from ingest.extractors.release_notes import SourceDocument, fetch_official_doc
from ingest.extractors.source_markers import ExtractedFact, extract_source_markers
from ingest.merge import build_graph_db, load_overrides

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
DOWNLOADS_DIR = ROOT_DIR / "downloads"


def _run_wheel_extraction(
    library: str,
    versions: list[str],
) -> tuple[list[tuple[ExtractedFact, str, str]], dict[str, str]]:
    """Download latest/boundary wheels, statically analyze them, and return facts + hashes."""
    wheel_dir = DOWNLOADS_DIR / "wheels" / library
    extract_root = DOWNLOADS_DIR / "extracted" / library
    facts: list[tuple[ExtractedFact, str, str]] = []
    wheel_hashes: dict[str, str] = {}

    # Analyze the oldest minor line and latest release to keep ingest fast and deterministic.
    targets = [versions[0], versions[-1]] if len(versions) >= 2 else versions
    extracted_dirs: list[tuple[str, Path]] = []

    for ver in targets:
        try:
            artifact = select_wheel_metadata(library, ver)
            whl = download_wheel(artifact, wheel_dir)
            wheel_hashes[ver] = artifact.sha256
            dest = extract_root / ver
            if not (dest / library).exists():
                safe_extract_wheel(whl, dest)
            extracted_dirs.append((ver, dest))
            marker_facts = extract_source_markers(dest, library, ver)
            src_url = f"https://pypi.org/project/{library}/{ver}/"
            for f in marker_facts:
                facts.append((f, src_url, f"{library} {ver} source markers"))
        except Exception as exc:
            print(f"[warn] wheel extraction skipped for {library}=={ver}: {exc}")

    if len(extracted_dirs) >= 2:
        old_ver, old_dir = extracted_dirs[0]
        new_ver, new_dir = extracted_dirs[-1]
        try:
            diff_facts = diff_package_versions(old_dir, new_dir, library, new_ver)
            diff_url = f"https://pypi.org/project/{library}/{new_ver}/"
            for f in diff_facts:
                facts.append((f, diff_url, f"{library} {old_ver} -> {new_ver} static API diff"))
        except Exception as exc:
            print(f"[warn] griffe diff skipped for {library} {old_ver}->{new_ver}: {exc}")

    return facts, wheel_hashes


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Deprecation Doctor data artifacts.")
    parser.add_argument(
        "--libraries",
        nargs="+",
        default=list(LIBRARY_SPECS.keys()),
        choices=list(LIBRARY_SPECS.keys()),
        help="Libraries to ingest.",
    )
    parser.add_argument(
        "--skip-wheels",
        action="store_true",
        help="Skip downloading wheels (use official docs + verified overrides only).",
    )
    args = parser.parse_args(argv)

    docs_cache = DOWNLOADS_DIR / "docs_cache"
    all_sources: list[SourceDocument] = []
    source_texts_by_url: dict[str, str] = {}
    extracted_facts: list[tuple[ExtractedFact, str, str]] = []
    manifest_libs: dict[str, object] = {}

    for lib_name in args.libraries:
        spec = LIBRARY_SPECS[lib_name]
        print(f"==> Fetching PyPI versions for {lib_name}...")
        versions = list_minor_line_versions(
            lib_name,
            min_version=spec.min_version,
            max_minors=spec.max_minors,
        )
        lib_sources: list[dict[str, str]] = []
        for doc_spec in spec.docs:
            doc = fetch_official_doc(
                library=lib_name,
                version=doc_spec.version,
                url=doc_spec.url,
                title=doc_spec.title,
                cache_dir=docs_cache,
            )
            all_sources.append(doc)
            source_texts_by_url[doc.url] = doc.text
            lib_sources.append({"url": doc.url, "title": doc.title, "sha256": doc.sha256})
            print(f"    doc: {doc.title} ({len(doc.text)} chars, sha={doc.sha256[:10]})")

        wheel_hashes: dict[str, str] = {}
        if not args.skip_wheels:
            wheel_facts, wheel_hashes = _run_wheel_extraction(lib_name, versions)
            extracted_facts.extend(wheel_facts)
            print(f"    extracted {len(wheel_facts)} static facts from wheels")

        manifest_libs[lib_name] = {
            "versions": versions,
            "latest": versions[-1],
            "sources": lib_sources,
            "wheel_sha256": wheel_hashes,
        }

    overrides_path = DATA_DIR / "overrides.yaml"
    override_entries, rejected_overrides = load_overrides(overrides_path, source_texts_by_url)
    print(
        f"==> Overrides loaded: {len(override_entries)} verified edges, "
        f"{len(rejected_overrides)} rejected"
    )
    if rejected_overrides:
        for item in rejected_overrides:
            print(f"    [rejected] {item}")

    counts = build_graph_db(
        output_path=DATA_DIR / "graph.db",
        sources=all_sources,
        override_entries=override_entries,
        extracted_facts=extracted_facts,
        aliases=KNOWN_ALIASES,
        review_queue_path=DATA_DIR / "review_queue.json",
        extra_review_items=rejected_overrides,
    )

    print("==> Graph counts:")
    for lib_name, stats in sorted(counts.items()):
        print(f"    {lib_name}: {stats['symbols']} symbols, {stats['edges']} edges")

    manifest_path = DATA_DIR / "manifest.json"
    existing_manifest: dict[str, object] = {}
    if manifest_path.exists():
        existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    merged_libs: dict[str, object] = {}
    if isinstance(existing_manifest.get("libraries"), dict):
        merged_libs.update(existing_manifest["libraries"])
    merged_libs.update(manifest_libs)

    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "models": {
            "llm_model": os.getenv("LLM_MODEL", "gemini-3.1-flash-lite"),
            "llm_fallback_model": os.getenv("LLM_FALLBACK_MODEL", "gemini-3.8-flash"),
            "embedding_model": os.getenv("EMBEDDING_MODEL", "gemini-embedding-2"),
            "embedding_dim": 768,
        },
        "retrieval": {
            "backend": "sqlite-fts5-numpy-rrf",
            "db": "data/retrieval.db",
        },
        "libraries": merged_libs,
        "graph_counts": counts,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"==> Wrote {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
