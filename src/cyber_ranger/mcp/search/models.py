from __future__ import annotations

from pydantic import BaseModel, Field


class SearchHit(BaseModel):
    title: str
    url: str
    content: str
    score: float | None = None
    published_date: str | None = None


class WebSearchResult(BaseModel):
    query: str
    answer: str | None = None
    results: list[SearchHit] = Field(default_factory=list)
    summary: str
    response_time_seconds: float | None = None


class ExtractedPage(BaseModel):
    url: str
    content: str


class FailedExtract(BaseModel):
    url: str
    error: str


class ExtractResult(BaseModel):
    pages: list[ExtractedPage] = Field(default_factory=list)
    failed: list[FailedExtract] = Field(default_factory=list)
    summary: str
    response_time_seconds: float | None = None
