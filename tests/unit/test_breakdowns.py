from typing import Any

import pytest

from perfil_cinefilo.analysis.breakdowns import breakdown, decade_of, presence_counts, weighted_counts
from perfil_cinefilo.catalog.tmdb_payload import film_from_payload
from perfil_cinefilo.domain.film import Film
from support.tmdb_payloads import movie_payload


def film(movie_id: int, **overrides: Any) -> Film:
    result = film_from_payload(movie_payload(movie_id, **overrides))
    assert result is not None
    return result


def test_rn22_weighted_counts_split_each_film():
    counts = weighted_counts([(18, 878), (18,), (18, 18)])

    assert counts == pytest.approx({18: 2.5, 878: 0.5})


def test_rn22_presence_counts_each_film_once_per_value():
    assert presence_counts([("FR", "DE"), ("FR",), ("FR", "FR")]) == {"FR": 3, "DE": 1}


def test_decade_of():
    assert decade_of(1979) == 1970
    assert decade_of(2000) == 2000


def test_rn21_distributions_use_only_features():
    films = [
        film(1, release_date="1979-01-01", runtime=160),
        film(2, release_date="2001-01-01", runtime=100),
        film(3, release_date="1902-01-01", runtime=14, genres=[{"id": 16, "name": "Animation"}]),
    ]

    result = breakdown(films)

    assert result.feature_count == 2
    assert result.short_count == 1
    assert result.median_year == 1990
    assert result.median_runtime == 130
    assert 16 not in result.genres
    assert result.decades == {1970: 1, 2000: 1}


def test_directors_need_at_least_two_films():
    other_director = {
        "cast": [],
        "crew": [{"id": 900, "name": "Outra Pessoa", "gender": 1, "job": "Director"}],
    }
    result = breakdown([film(1), film(2), film(3, credits=other_director)])

    assert [(person.name, count) for person, count in result.directors.items()] == [("Andrei Tarkovsky", 2)]
