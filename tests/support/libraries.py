from typing import Any

from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.catalog.tmdb_payload import film_from_payload
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.library import Library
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
) -> Library:
    return Library(
        username="pessoa_teste",
        films={item.tmdb_id: item for item in films},
        ratings=ratings or {},
        liked=frozenset(liked or set()),
        viewings=(),
        unmatched_count=0,
    )


def keywords(*names: str) -> dict[str, Any]:
    # Formato do TMDB para o campo "keywords" do filme
    return {"keywords": [{"id": index, "name": name} for index, name in enumerate(names, start=1)]}


def genres(*identifiers: int) -> list[dict[str, Any]]:
    return [{"id": identifier, "name": f"Gênero {identifier}"} for identifier in identifiers]


def crew(role: str, *person_ids: int, gender: int = 2) -> list[dict[str, Any]]:
    return [
        {"id": person_id, "name": f"Pessoa {person_id}", "gender": gender, "job": role}
        for person_id in person_ids
    ]


def cast(*person_ids: int) -> list[dict[str, Any]]:
    return [
        {"id": person_id, "name": f"Pessoa {person_id}", "gender": 2, "order": order}
        for order, person_id in enumerate(person_ids)
    ]
