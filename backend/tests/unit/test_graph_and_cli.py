"""Unit tests for the read-only GraphStore and CLI reviewer."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app.analyzer.ast_analyzer import analyze_code
from app.cli import main as cli_main
from app.graph.store import GraphStore, create_graph_schema


def _seed_test_graph(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    create_graph_schema(conn)
    conn.execute(
        "INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "pydantic:mig",
            "pydantic",
            "2.0",
            "https://pydantic.dev/docs/validation/latest/get-started/migration/",
            "Pydantic V2 Migration Guide",
            "2026-12-26T00:00:00Z",
            "abc123",
        ),
    )
    conn.execute(
        "INSERT INTO symbols VALUES (?, ?, ?, ?)",
        ("pydantic:pydantic.BaseModel.dict", "pydantic", "pydantic.BaseModel.dict", "method"),
    )
    conn.execute(
        "INSERT INTO aliases VALUES (?, ?)",
        ("pydantic.main.BaseModel.dict", "pydantic:pydantic.BaseModel.dict"),
    )
    edge_sql = (
        "INSERT INTO edges "
        "(symbol_id, type, version, target_path, source_id, evidence, extractor, confidence) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
    )
    conn.execute(
        edge_sql,
        (
            "pydantic:pydantic.BaseModel.dict",
            "deprecated_in",
            "2.0",
            None,
            "pydantic:mig",
            "`dict()` | `model_dump()`",
            "override",
            1.0,
        ),
    )
    conn.execute(
        edge_sql,
        (
            "pydantic:pydantic.BaseModel.dict",
            "replaced_by",
            None,
            "model_dump",
            "pydantic:mig",
            "`dict()` | `model_dump()`",
            "override",
            1.0,
        ),
    )
    conn.execute(
        "INSERT INTO symbols VALUES (?, ?, ?, ?)",
        ("pydantic:pydantic.Field.regex", "pydantic", "pydantic.Field.regex", "parameter"),
    )
    conn.execute(
        edge_sql,
        (
            "pydantic:pydantic.Field.regex",
            "removed_in",
            "2.0",
            None,
            "pydantic:mig",
            "`regex` (use `pattern` instead)",
            "override",
            1.0,
        ),
    )
    conn.commit()
    conn.close()


def test_graph_store_confirmed_alias_and_possible(tmp_path: Path) -> None:
    db_path = tmp_path / "graph.db"
    _seed_test_graph(db_path)

    with GraphStore(db_path) as store:
        # Alias lookup works.
        edges = store.lookup_symbol("pydantic", "pydantic.main.BaseModel.dict")
        assert len(edges) == 2

        # Confirmed call.
        res = analyze_code(
            "from pydantic import BaseModel\nclass U(BaseModel):\n    a: int\nU(a=1).dict()\n"
        )
        findings, notes = store.check_symbols(res.symbols, "pydantic", "2.10.0")
        assert len(findings) == 1
        assert findings[0].status == "deprecated"
        assert findings[0].replacement == "model_dump"
        assert notes == []

        # Before deprecation -> informational note only, no finding.
        findings_old, notes_old = store.check_symbols(res.symbols, "pydantic", "1.10.15")
        assert findings_old == []
        assert len(notes_old) == 1

        # Unknown receiver -> possible finding only.
        res_unknown = analyze_code("def f(x):\n    return x.dict()\n")
        findings_pos, _ = store.check_symbols(res_unknown.symbols, "pydantic", "2.10.0")
        assert len(findings_pos) == 1
        assert findings_pos[0].status == "possible"
        assert findings_pos[0].underlying_status == "deprecated"

        # Known URL list.
        urls = store.list_known_urls("pydantic")
        assert "https://pydantic.dev/docs/validation/latest/get-started/migration/" in urls


def test_graph_store_missing_raises(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.db"
    try:
        GraphStore(missing)
    except FileNotFoundError:
        return
    raise AssertionError("Expected FileNotFoundError")


def test_cli_check_exit_codes_and_github_format(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    db_path = tmp_path / "graph.db"
    _seed_test_graph(db_path)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"libraries": {"pydantic": {"versions": ["2.10.0"]}}}),
        encoding="utf-8",
    )

    sample = tmp_path / "sample.py"
    sample.write_text(
        "from pydantic import BaseModel, Field\n"
        "class U(BaseModel):\n"
        "    name: str = Field(..., regex='^a')\n"
        "U(name='a').dict()\n",
        encoding="utf-8",
    )

    # Default exit code is 0 even when findings exist.
    rc = cli_main(
        [
            "check",
            str(sample),
            "--library",
            "pydantic",
            "--format",
            "github",
            "--graph-db",
            str(db_path),
            "--manifest",
            str(manifest),
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "::warning file=" in out
    assert "pydantic.Field.regex is removed" in out
    assert "pydantic.BaseModel.dict is deprecated" in out

    # --fail-on removed returns 1.
    rc_fail = cli_main(
        [
            "check",
            str(sample),
            "--library",
            "pydantic",
            "--version",
            "2.10.0",
            "--fail-on",
            "removed",
            "--graph-db",
            str(db_path),
        ]
    )
    assert rc_fail == 1

    # Clean file prints "No known issue found".
    clean = tmp_path / "clean.py"
    clean.write_text("x = 1\n", encoding="utf-8")
    rc_clean = cli_main(
        [
            "check",
            str(clean),
            "--library",
            "pydantic",
            "--version",
            "2.10.0",
            "--graph-db",
            str(db_path),
        ]
    )
    assert rc_clean == 0
    assert "No known issue found" in capsys.readouterr().out
