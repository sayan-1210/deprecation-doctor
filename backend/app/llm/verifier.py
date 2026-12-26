"""Post-LLM verification: drop unknown citations and validate suggested code statically."""

from __future__ import annotations

from app.analyzer.ast_analyzer import analyze_code
from app.graph.store import GraphStore
from app.llm.client import AskCitationOutput


def filter_known_citations(
    citations: list[AskCitationOutput],
    allowed_urls: set[str],
) -> list[AskCitationOutput]:
    """Drop any LLM citation whose URL was not retrieved or stored in official sources."""
    return [c for c in citations if c.url in allowed_urls and c.quote.strip()]


def verify_suggested_code(
    suggested_code: str | None,
    *,
    library: str,
    version: str,
    graph_store: GraphStore,
) -> tuple[str | None, str | None]:
    """Validate LLM-suggested code with ast.parse + analyzer + graph lookup.

    Returns ``(verified_code_or_none, optional_notice)``.
    If the suggestion has a syntax error or still contains confirmed removed/deprecated
    symbols, omit it rather than misleading the developer.
    """
    if not suggested_code or not suggested_code.strip():
        return None, None
    analysis = analyze_code(suggested_code)
    if not analysis.ok:
        return None, "AI suggested code was omitted because it did not parse as valid Python."
    findings, _notes = graph_store.check_symbols(analysis.symbols, library, version)
    bad = [f for f in findings if f.status in {"removed", "deprecated"}]
    if bad:
        return (
            None,
            "AI suggested code was omitted because it still contained deprecated or removed APIs.",
        )
    return suggested_code, None
