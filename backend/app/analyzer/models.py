"""Data models for static AST analysis results."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

SymbolConfidence = Literal["confirmed", "possible"]
SymbolKind = Literal[
    "import",
    "attribute",
    "call",
    "method_call",
    "decorator",
    "kwarg",
    "nested_class",
    "config_attr",
    "class_base",
]


@dataclass(frozen=True)
class ResolvedSymbol:
    """A single symbol reference resolved statically from Python source text."""

    line: int
    column: int
    symbol_path: str
    kind: SymbolKind
    confidence: SymbolConfidence
    raw_name: str
    receiver_type: str | None = None


@dataclass(frozen=True)
class AnalysisError:
    """Structured parse or safety error returned instead of raising."""

    code: Literal["syntax_error", "input_too_complex", "invalid_input"]
    message: str
    line: int | None = None


@dataclass(frozen=True)
class AnalysisResult:
    """Outcome of running the static analyzer on one Python snippet."""

    symbols: list[ResolvedSymbol] = field(default_factory=list)
    error: AnalysisError | None = None

    @property
    def ok(self) -> bool:
        return self.error is None
