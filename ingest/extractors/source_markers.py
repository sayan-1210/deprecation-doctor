"""AST-based extractor for deprecation decorators and warnings.warn() in wheels."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

_DEPRECATION_DECORATORS: frozenset[str] = frozenset(
    {
        "deprecated",
        "deprecate",
        "deprecate_kwarg",
        "deprecate_nonkeyword_arguments",
        "deprecated_params",
        "_deprecate_with_config",
    }
)

_DEPRECATION_WARNINGS: frozenset[str] = frozenset(
    {
        "DeprecationWarning",
        "FutureWarning",
        "PendingDeprecationWarning",
        "PydanticDeprecatedSince20",
        "PydanticDeprecationWarning",
        "SADeprecationWarning",
        "RemovedIn20Warning",
        "RemovedInSQLAlchemy20Warning",
        "NumPyDeprecationWarning",
        "VisibleDeprecationWarning",
    }
)

_VERSION_RE = re.compile(r"\b(\d+\.\d+(?:\.\d+)?)\b")


@dataclass(frozen=True)
class ExtractedFact:
    library: str
    symbol_path: str
    kind: str  # function, method, class, attribute, parameter
    edge_type: str  # deprecated_in, removed_in, legacy_in, replaced_by
    version: str | None
    target_path: str | None
    evidence: str
    extractor: str
    confidence: float


def _module_path_from_file(package_root: Path, file_path: Path, library: str) -> str | None:
    rel = file_path.relative_to(package_root)
    parts = list(rel.parts)
    if not parts or parts[0] != library:
        return None
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    elif parts[-1].endswith((".py", ".pyi")):
        parts[-1] = parts[-1].rsplit(".", 1)[0]
    return ".".join(parts)


def _decorator_name(node: ast.AST) -> str | None:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _extract_str_arg(call: ast.Call) -> str | None:
    if call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str):
        return call.args[0].value.strip()
    for kw in call.keywords:
        if (
            kw.arg in {"message", "msg", "reason"}
            and isinstance(kw.value, ast.Constant)
            and isinstance(kw.value.value, str)
        ):
            return kw.value.value.strip()
    return None


def _infer_version_from_warning(call: ast.Call, fallback_version: str) -> str:
    msg = _extract_str_arg(call) or ""
    match = _VERSION_RE.search(msg)
    if match:
        return match.group(1)
    for kw in call.keywords:
        if (
            kw.arg in {"version", "since", "deprecated_in"}
            and isinstance(kw.value, ast.Constant)
            and isinstance(kw.value.value, str)
        ):
            return kw.value.value.strip()
    return fallback_version


def _warning_category(call: ast.Call) -> str | None:
    candidates: list[ast.AST] = []
    if len(call.args) >= 2:
        candidates.append(call.args[1])
    for kw in call.keywords:
        if kw.arg == "category":
            candidates.append(kw.value)
    for cand in candidates:
        if isinstance(cand, ast.Name) and cand.id in _DEPRECATION_WARNINGS:
            return cand.id
        if isinstance(cand, ast.Attribute) and cand.attr in _DEPRECATION_WARNINGS:
            return cand.attr
    return None


def extract_source_markers(
    package_root: Path,
    library: str,
    version: str,
) -> list[ExtractedFact]:
    """Scan unpacked ``.py``/``.pyi`` files statically with ``ast.parse``."""
    facts: list[ExtractedFact] = []
    lib_dir = package_root / library
    if not lib_dir.exists():
        return facts

    for file_path in sorted(lib_dir.rglob("*.py*")):
        if file_path.suffix not in {".py", ".pyi"}:
            continue
        mod_path = _module_path_from_file(package_root, file_path, library)
        if not mod_path:
            continue
        try:
            text = file_path.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(text)
        except (OSError, SyntaxError, RecursionError, ValueError):
            continue

        _walk_scope(tree.body, library, version, mod_path, None, facts)

    return facts


def _walk_scope(
    stmts: list[ast.stmt],
    library: str,
    version: str,
    prefix: str,
    enclosing_class: str | None,
    facts: list[ExtractedFact],
) -> None:
    for stmt in stmts:
        if isinstance(stmt, ast.ClassDef):
            if stmt.name.startswith("_"):
                continue
            full = f"{prefix}.{stmt.name}"
            for dec in stmt.decorator_list:
                dec_name = _decorator_name(dec)
                if dec_name in _DEPRECATION_DECORATORS:
                    msg = _extract_str_arg(dec) if isinstance(dec, ast.Call) else dec_name
                    dep_ver = (
                        _infer_version_from_warning(dec, version)
                        if isinstance(dec, ast.Call)
                        else version
                    )
                    facts.append(
                        ExtractedFact(
                            library=library,
                            symbol_path=full,
                            kind="class",
                            edge_type="deprecated_in",
                            version=dep_ver,
                            target_path=None,
                            evidence=(msg or f"@{dec_name}")[:300],
                            extractor="source_marker",
                            confidence=0.9,
                        )
                    )
            _walk_scope(stmt.body, library, version, full, stmt.name, facts)

        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name.startswith("_"):
                continue
            full = f"{prefix}.{stmt.name}"
            kind = "method" if enclosing_class else "function"
            found = False
            for dec in stmt.decorator_list:
                dec_name = _decorator_name(dec)
                if dec_name in _DEPRECATION_DECORATORS:
                    msg = _extract_str_arg(dec) if isinstance(dec, ast.Call) else dec_name
                    dep_ver = (
                        _infer_version_from_warning(dec, version)
                        if isinstance(dec, ast.Call)
                        else version
                    )
                    facts.append(
                        ExtractedFact(
                            library=library,
                            symbol_path=full,
                            kind=kind,
                            edge_type="deprecated_in",
                            version=dep_ver,
                            target_path=None,
                            evidence=(msg or f"@{dec_name}")[:300],
                            extractor="source_marker",
                            confidence=0.9,
                        )
                    )
                    found = True
                    break
            if not found:
                for node in ast.walk(stmt):
                    if not isinstance(node, ast.Call):
                        continue
                    if not (
                        (isinstance(node.func, ast.Attribute) and node.func.attr == "warn")
                        or (isinstance(node.func, ast.Name) and node.func.id == "warn")
                    ):
                        continue
                    cat = _warning_category(node)
                    if cat is None:
                        continue
                    msg = _extract_str_arg(node) or f"warnings.warn(..., {cat})"
                    dep_ver = _infer_version_from_warning(node, version)
                    facts.append(
                        ExtractedFact(
                            library=library,
                            symbol_path=full,
                            kind=kind,
                            edge_type="deprecated_in",
                            version=dep_ver,
                            target_path=None,
                            evidence=msg[:300],
                            extractor="source_marker",
                            confidence=0.82,
                        )
                    )
                    break
