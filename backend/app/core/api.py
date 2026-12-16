"""Response envelope, money types, pagination and sorting shared by every module."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from fastapi import Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import Unprocessable

T = TypeVar("T")
CENT = Decimal("0.01")

_as_string = PlainSerializer(lambda v: f"{v:.2f}", return_type=str, when_used="json")
MoneyOut = Annotated[Decimal, _as_string]
Money = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2), _as_string]
MoneyOrZero = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2), _as_string]


def _sane_date(value: date) -> date:
    if not 2000 <= value.year <= 2100:
        raise ValueError("Date must be between 2000 and 2100.")
    return value


BusinessDate = Annotated[date, AfterValidator(_sane_date)]


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class Data(BaseModel, Generic[T]):
    data: T


class Meta(BaseModel):
    page: int
    page_size: int
    total: int


class Page(BaseModel, Generic[T]):
    data: list[T]
    meta: Meta


@dataclass
class Paging:
    page: int = Query(1, ge=1)
    page_size: int = Query(25, ge=1, le=100)
    sort: str | None = Query(None, max_length=40)
    search: str | None = Query(None, max_length=100)


def like(term: str) -> str:
    """A contains-pattern with the user's wildcards escaped. Use with .ilike(..., escape='\\\\')."""
    escaped = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def apply_sort(query: Select, sort: str | None, allowed: dict, default: str) -> Select:
    name = sort or default
    column = allowed.get(name.lstrip("-"))
    if column is None:
        raise Unprocessable(f"Cannot sort by '{name.lstrip('-')}'.")
    return query.order_by(column.desc() if name.startswith("-") else column.asc())


def paginate(db: Session, query: Select, paging: Paging) -> tuple[list, Meta]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = db.execute(query.limit(paging.page_size).offset((paging.page - 1) * paging.page_size)).all()
    return rows, Meta(page=paging.page, page_size=paging.page_size, total=total)
