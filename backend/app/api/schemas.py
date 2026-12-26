"""Pydantic v2 request and response schemas for the Deprecation Doctor API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

LibraryName = Literal["pydantic", "pandas", "numpy", "sqlalchemy"]


class CitationSchema(BaseModel):
    title: str
    url: str
    quote: str


class FindingSchema(BaseModel):
    line: int
    symbol: str
    status: Literal["removed", "deprecated", "legacy", "possible"]
    since: str | None = None
    replacement: str | None = None
    explanation: str = ""
    citations: list[CitationSchema] = Field(default_factory=list)


class CheckRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=20_000)
    library: LibraryName
    version: str = Field(..., min_length=1, max_length=32)


class CheckResponse(BaseModel):
    findings: list[FindingSchema]
    suggested_code: str | None = None
    degraded: bool = False
    notices: list[str] = Field(default_factory=list)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    library: LibraryName
    version: str = Field(..., min_length=1, max_length=32)


class AskResponse(BaseModel):
    answer: str
    citations: list[CitationSchema] = Field(default_factory=list)
    found: bool


class ErrorDetail(BaseModel):
    code: str
    message: str
    line: int | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
