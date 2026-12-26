"""Official release-notes fetcher, evidence verifier, and chunker."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from ingest.allowlist import fetch_allowed_text
from ingest.extractors.source_markers import ExtractedFact
from ingest.html_text import html_to_markdown


@dataclass(frozen=True)
class SourceDocument:
    source_id: str
    library: str
    version: str
    url: str
    title: str
    text: str
    sha256: str


@dataclass(frozen=True)
class DocChunk:
    chunk_id: str
    library: str
    version: str
    url: str
    title: str
    heading: str
    symbol_paths: list[str]
    text: str


def verify_evidence_substring(evidence: str, source_text: str) -> bool:
    """Strictly verify that extracted evidence exists verbatim inside the source text."""
    ev = evidence.strip()
    if len(ev) < 8:
        return False
    norm_ev = re.sub(r"\s+", " ", ev)
    norm_src = re.sub(r"\s+", " ", source_text)
    return norm_ev in norm_src


def fetch_official_doc(
    *,
    library: str,
    version: str,
    url: str,
    title: str,
    cache_dir: Path,
) -> SourceDocument:
    """Fetch an official documentation page with SHA-256 disk caching."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    cache_file = cache_dir / f"{library}_{key}.json"
    if cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        return SourceDocument(
            source_id=str(data["source_id"]),
            library=library,
            version=version,
            url=str(data["url"]),
            title=str(data["title"]),
            text=str(data["text"]),
            sha256=str(data["sha256"]),
        )

    final_url, html = fetch_allowed_text(url, timeout=40.0)
    md = html_to_markdown(html)
    sha = hashlib.sha256(md.encode("utf-8")).hexdigest()
    source_id = f"{library}:{key}"
    doc = SourceDocument(
        source_id=source_id,
        library=library,
        version=version,
        url=final_url,
        title=title,
        text=md,
        sha256=sha,
    )
    cache_file.write_text(
        json.dumps(
            {
                "source_id": doc.source_id,
                "library": doc.library,
                "version": doc.version,
                "url": doc.url,
                "title": doc.title,
                "text": doc.text,
                "sha256": doc.sha256,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return doc


_SYMBOL_TOKEN_RE = re.compile(
    r"\b(?:BaseModel|Field|ConfigDict|DataFrame|Series|Index|Engine|Connection|Session|Query|"
    r"pydantic|pandas|numpy|np|pd|sqlalchemy)(?:\.[A-Za-z_][A-Za-z0-9_]*){0,3}\b"
)


def extract_symbol_paths(text: str, library: str) -> list[str]:
    """Extract canonical candidate symbol paths mentioned in a documentation chunk."""
    found: set[str] = set()
    for match in _SYMBOL_TOKEN_RE.findall(text):
        path = match
        if path.startswith("np."):
            path = f"numpy.{path[3:]}"
        elif path.startswith("pd."):
            path = f"pandas.{path[3:]}"
        elif path.startswith(("BaseModel.", "Field", "ConfigDict")):
            path = f"pydantic.{path}"
        elif path.startswith(("DataFrame.", "Series.", "Index.")):
            path = f"pandas.{path}"
        elif path.startswith(("Engine.", "Connection.", "Session.", "Query.")):
            path = f"sqlalchemy.{path}"
        if path.startswith(f"{library}."):
            found.add(path)
    return sorted(found)


def chunk_markdown(
    doc: SourceDocument,
    *,
    max_chars: int = 2400,
    min_chars: int = 200,
) -> list[DocChunk]:
    """Chunk Markdown by headings while keeping fenced code blocks intact."""
    lines = doc.text.splitlines()
    sections: list[tuple[str, list[str]]] = []
    heading = doc.title
    buf: list[str] = []

    in_code = False
    for line in lines:
        if line.strip().startswith("```"):
            in_code = not in_code
            buf.append(line)
            continue
        if not in_code and re.match(r"^#{1,4}\s+", line):
            if buf:
                sections.append((heading, buf))
                buf = []
            heading = re.sub(r"^#{1,4}\s+", "", line).strip() or doc.title
            buf.append(line)
        else:
            buf.append(line)
    if buf:
        sections.append((heading, buf))

    chunks: list[DocChunk] = []
    idx = 0
    for sec_heading, sec_lines in sections:
        # Split oversized sections on blank lines outside code blocks.
        piece: list[str] = []
        piece_len = 0
        code_open = False
        for line in sec_lines:
            if line.strip().startswith("```"):
                code_open = not code_open
            piece.append(line)
            piece_len += len(line) + 1
            if not code_open and piece_len >= max_chars and line.strip() == "":
                body = "\n".join(piece).strip()
                if len(body) >= min_chars:
                    chunks.append(_make_chunk(doc, sec_heading, body, idx))
                    idx += 1
                piece = []
                piece_len = 0
        tail = "\n".join(piece).strip()
        if len(tail) >= min_chars:
            chunks.append(_make_chunk(doc, sec_heading, tail, idx))
            idx += 1
    return chunks


def _make_chunk(doc: SourceDocument, heading: str, text: str, idx: int) -> DocChunk:
    cid = hashlib.sha256(f"{doc.url}:{doc.version}:{idx}:{heading}".encode()).hexdigest()[:20]
    return DocChunk(
        chunk_id=f"{doc.library}_{cid}",
        library=doc.library,
        version=doc.version,
        url=doc.url,
        title=doc.title,
        heading=heading,
        symbol_paths=extract_symbol_paths(text, doc.library),
        text=text,
    )


def filter_verified_facts(
    candidates: list[ExtractedFact],
    source_text: str,
) -> list[ExtractedFact]:
    """Keep only facts whose evidence quote is an exact substring of ``source_text`` (T14)."""
    return [f for f in candidates if verify_evidence_substring(f.evidence, source_text)]
