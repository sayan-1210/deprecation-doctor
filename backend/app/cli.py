"""Offline CLI reviewer: checks Python files against data/graph.db with no LLM or secrets."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from app.analyzer.ast_analyzer import analyze_code
from app.core.config import ROOT_DIR
from app.graph.store import GraphFinding, GraphStore

_SEVERITY_RANK: dict[str, int] = {
    "legacy": 1,
    "deprecated": 2,
    "removed": 3,
}


def _collect_python_files(paths: Sequence[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_file() and path.suffix == ".py":
            files.append(path)
        elif path.is_dir():
            files.extend(sorted(p for p in path.rglob("*.py") if p.is_file()))
    return files


def _load_default_version(library: str, manifest_path: Path) -> str | None:
    if not manifest_path.exists():
        return None
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    lib_info = data.get("libraries", {}).get(library)
    if not isinstance(lib_info, dict):
        return None
    versions = lib_info.get("versions", [])
    return str(versions[-1]) if versions else None


def _format_finding(path: Path, finding: GraphFinding, fmt: str) -> str:
    rep = f" Use {finding.replacement} instead." if finding.replacement else ""
    since = f" since {finding.since}" if finding.since else ""
    status_detail = (
        f"possible ({finding.underlying_status})"
        if finding.status == "possible" and finding.underlying_status
        else finding.status
    )
    msg = f"{finding.symbol} is {status_detail}{since}.{rep}"
    if fmt == "github":
        safe_msg = msg.replace("\n", " ").replace("\r", " ")
        return f"::warning file={path.as_posix()},line={finding.line}::{safe_msg}"
    return f"{path.as_posix()}:{finding.line}: [{status_detail}] {msg}"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="deprecation-doctor",
        description="Static deprecation checker using the local symbol graph (no LLM).",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="Check Python files for deprecated or removed APIs.")
    check.add_argument("paths", nargs="+", help="Python files or directories to scan.")
    check.add_argument(
        "--library",
        required=True,
        choices=["pydantic", "pandas", "numpy", "sqlalchemy"],
        help="Target library to check against.",
    )
    check.add_argument(
        "--version",
        dest="target_version",
        default=None,
        help="Target library version (defaults to latest in data/manifest.json).",
    )
    check.add_argument(
        "--fail-on",
        choices=["removed", "deprecated", "legacy"],
        default=None,
        help="Exit with code 1 if any confirmed finding is at or above this severity.",
    )
    check.add_argument(
        "--format",
        choices=["text", "github"],
        default="text",
        help="Output format.",
    )
    check.add_argument(
        "--graph-db",
        type=Path,
        default=ROOT_DIR / "data" / "graph.db",
        help="Path to graph.db.",
    )
    check.add_argument(
        "--manifest",
        type=Path,
        default=ROOT_DIR / "data" / "manifest.json",
        help="Path to manifest.json.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning process exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    version: str | None = args.target_version or _load_default_version(args.library, args.manifest)
    if not version:
        print(f"Error: no target version provided for {args.library}.", file=sys.stderr)
        return 2

    files = _collect_python_files(args.paths)
    if not files:
        print("No Python files found to check.")
        return 0

    fail_rank = _SEVERITY_RANK[args.fail_on] if args.fail_on else None
    should_fail = False
    total_findings = 0

    with GraphStore(args.graph_db) as store:
        for file_path in files:
            try:
                source = file_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                print(f"{file_path}: unable to read ({exc})", file=sys.stderr)
                continue
            analysis = analyze_code(source)
            if not analysis.ok:
                err_msg = analysis.error.message if analysis.error else "parse error"
                print(f"{file_path}: skipped ({err_msg})", file=sys.stderr)
                continue
            findings, _notes = store.check_symbols(analysis.symbols, args.library, version)
            for finding in findings:
                total_findings += 1
                print(_format_finding(file_path, finding, args.format))
                if (
                    fail_rank is not None
                    and finding.status != "possible"
                    and _SEVERITY_RANK.get(finding.status, 0) >= fail_rank
                ):
                    should_fail = True

    if total_findings == 0:
        print(
            f"No known issue found for {args.library} {version}. "
            "This does not prove the code is correct."
        )
    return 1 if should_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
