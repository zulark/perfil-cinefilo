from typing import Any

from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.catalog.tmdb_payload import film_from_payload
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.library import Library, Mode
from perfil_cinefilo.settings import load_analysis_config
from support.tmdb_payloads import movie_payload


def analysis_config() -> AnalysisConfig:
    return load_analysis_config()


def film(movie_id: int, **overrides: Any) -> Film:
    result = film_from_payload(movie_payload(movie_id, **overrides))
    assert result is not None
    return result


def library(
    films: list[Film],
    ratings: dict[int, float] | None = None,
    liked: set[int] | None = None,
    mode: Mode = Mode.QUICK,
) -> Library:
    return Library(
        mode=mode,
        username="pessoa_teste",
        films={item.tmdb_id: item for item in films},
        ratings=ratings or {},
        liked=frozenset(liked or set()),
        viewings=(),
        unmatched_count=0,
    )
