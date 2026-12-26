"""Unit tests for ingestion allowlist, safe extraction, extractors, and evidence check."""

from __future__ import annotations

import zipfile
from pathlib import Path

import httpx
import pytest
from ingest.allowlist import DisallowedURLError, fetch_allowed_bytes, validate_url
from ingest.downloader import UnsafeArchiveError, safe_extract_wheel
from ingest.extractors.release_notes import (
    SourceDocument,
    chunk_markdown,
    filter_verified_facts,
    verify_evidence_substring,
)
from ingest.extractors.source_markers import ExtractedFact, extract_source_markers
from ingest.html_text import html_to_markdown


def test_allowlist_blocks_disallowed_hosts_and_redirects() -> None:
    assert validate_url("https://docs.pydantic.dev/latest/").startswith("https://")
    with pytest.raises(DisallowedURLError):
        validate_url("http://docs.pydantic.dev/latest/")
    with pytest.raises(DisallowedURLError):
        validate_url("https://evil.example.com/payload")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "docs.pydantic.dev":
            return httpx.Response(302, headers={"Location": "https://evil.example.com/ssrf"})
        return httpx.Response(200, text="bad")

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(DisallowedURLError),
    ):
        fetch_allowed_bytes("https://docs.pydantic.dev/old", client=client)


def test_safe_extract_wheel_rejects_traversal(tmp_path: Path) -> None:
    bad_whl = tmp_path / "evil.whl"
    with zipfile.ZipFile(bad_whl, "w") as zf:
        zf.writestr("../escape.py", "print('boom')")
    with pytest.raises(UnsafeArchiveError):
        safe_extract_wheel(bad_whl, tmp_path / "out")

    abs_whl = tmp_path / "abs.whl"
    with zipfile.ZipFile(abs_whl, "w") as zf:
        zf.writestr("/etc/passwd.py", "x = 1")
    with pytest.raises(UnsafeArchiveError):
        safe_extract_wheel(abs_whl, tmp_path / "out2")

    ok_whl = tmp_path / "ok.whl"
    with zipfile.ZipFile(ok_whl, "w") as zf:
        zf.writestr("pkg/__init__.py", "VALUE = 1\n")
        zf.writestr("pkg/data.txt", "ignored")
    extracted = safe_extract_wheel(ok_whl, tmp_path / "out3")
    assert len(extracted) == 1
    assert extracted[0].name == "__init__.py"


def test_source_markers_extractor_on_fixture(tmp_path: Path) -> None:
    pkg = tmp_path / "demo"
    pkg.mkdir()
    (pkg / "__init__.py").write_text(
        "import warnings\n"
        "@deprecated('Use new_fn; deprecated since 1.5')\n"
        "def old_fn():\n"
        "    pass\n"
        "class MyCls:\n"
        "    def old_method(self):\n"
        "        warnings.warn('deprecated in 1.6', DeprecationWarning)\n",
        encoding="utf-8",
    )
    facts = extract_source_markers(tmp_path, "demo", "2.0")
    by_path = {f.symbol_path: f for f in facts}
    assert by_path["demo.old_fn"].version == "1.5"
    assert by_path["demo.MyCls.old_method"].version == "1.6"


def test_evidence_substring_verification_and_chunking() -> None:
    source = "The `dict()` method is deprecated in favor of `model_dump()`."
    assert verify_evidence_substring("deprecated in favor of `model_dump()`", source)
    assert not verify_evidence_substring("invented fake quote from thin air", source)

    real = ExtractedFact(
        library="pydantic",
        symbol_path="pydantic.BaseModel.dict",
        kind="method",
        edge_type="deprecated_in",
        version="2.0",
        target_path=None,
        evidence="deprecated in favor of `model_dump()`",
        extractor="release_notes",
        confidence=0.9,
    )
    fake = ExtractedFact(
        library="pydantic",
        symbol_path="pydantic.BaseModel.fake",
        kind="method",
        edge_type="removed_in",
        version="2.0",
        target_path=None,
        evidence="completely invented quote",
        extractor="release_notes",
        confidence=0.9,
    )
    assert filter_verified_facts([real, fake], source) == [real]

    html = (
        "<html><nav>skip</nav><h1>Migration</h1>"
        "<p>Use model_dump instead of dict.</p>"
        "<pre>user.model_dump()</pre></html>"
    )
    md = html_to_markdown(html)
    assert "skip" not in md
    assert "# Migration" in md
    assert "```python" in md

    doc = SourceDocument(
        source_id="p:1",
        library="pydantic",
        version="2.0",
        url="https://pydantic.dev/docs/",
        title="Guide",
        text=md + "\n\n" + ("BaseModel.dict() is deprecated. " * 10),
        sha256="abc",
    )
    chunks = chunk_markdown(doc, min_chars=50)
    assert len(chunks) >= 1
    assert "pydantic.BaseModel.dict" in chunks[0].symbol_paths
