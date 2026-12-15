"""Shared request/response schemas."""
from datetime import date
from math import ceil
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class FilterParams(BaseModel):
    """Global dashboard filters (all optional)."""

    start_date: date | None = None
    end_date: date | None = None
    regions: list[str] = Field(default_factory=list)
    business_units: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    channels: list[str] = Field(default_factory=list)


class PageParams(BaseModel):
    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def build(cls, items: list, total: int, params: PageParams) -> "Page":
        return cls(items=items, total=total, page=params.page, page_size=params.page_size,
                   pages=ceil(total / params.page_size) if params.page_size else 0)


class Message(BaseModel):
    message: str
