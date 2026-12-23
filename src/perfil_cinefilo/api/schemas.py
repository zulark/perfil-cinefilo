from typing import Any, Literal

from pydantic import BaseModel


class AnalysisRequest(BaseModel):
    username: str
    locale: str | None = None
    refresh: bool = False


class ProgressBody(BaseModel):
    done: int
    total: int | None


class ErrorBody(BaseModel):
    code: str
    message: str


class AnalysisBody(BaseModel):
    id: str
    username: str
    status: Literal["running", "done", "failed"]
    stage: Literal["films", "matching", "details", "reading"]
    progress: ProgressBody
    profile: dict[str, Any] | None
    error: ErrorBody | None


class VersionsBody(BaseModel):
    engine: str
    population: str | None
    texts: str


class CatalogBody(BaseModel):
    films: int


class HealthBody(BaseModel):
    status: Literal["ok"]
    versions: VersionsBody
    catalog: CatalogBody
