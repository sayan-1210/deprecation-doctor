"""Static-only API diff extractor using Griffe (allow_inspection=False)."""

from __future__ import annotations

from pathlib import Path

from griffe import BreakageKind, find_breaking_changes, load

from ingest.extractors.source_markers import ExtractedFact


def diff_package_versions(
    old_root: Path,
    new_root: Path,
    library: str,
    new_version: str,
) -> list[ExtractedFact]:
    """Compare two extracted wheel directories statically using Griffe.

    Never imports either package (``allow_inspection=False``).
    Only emits public symbol removals with explicit confidence below overrides.
    """
    if not (old_root / library).exists() or not (new_root / library).exists():
        return []

    old_mod = load(
        library,
        search_paths=[str(old_root)],
        allow_inspection=False,
        resolve_aliases=False,
    )
    new_mod = load(
        library,
        search_paths=[str(new_root)],
        allow_inspection=False,
        resolve_aliases=False,
    )

    facts: list[ExtractedFact] = []
    for breakage in find_breaking_changes(old_mod, new_mod):
        if breakage.kind == BreakageKind.OBJECT_REMOVED:
            obj_path = breakage.obj.path
            # Skip private/internal modules and dunder methods.
            parts = obj_path.split(".")
            if any(p.startswith("_") for p in parts):
                continue
            kind = breakage.obj.kind.value
            facts.append(
                ExtractedFact(
                    library=library,
                    symbol_path=obj_path,
                    kind=kind,
                    edge_type="removed_in",
                    version=new_version,
                    target_path=None,
                    evidence=f"Removed in static API diff vs previous release ({obj_path}).",
                    extractor="griffe_diff",
                    confidence=0.75,
                )
            )
    return facts
