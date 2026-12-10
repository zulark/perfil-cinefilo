import pytest

from perfil_cinefilo.analysis.metrics import (
    adrenaline_share,
    average_ranks,
    director_loyalty_share,
    mean_rating,
    median_log_votes,
    median_release_year,
    median_runtime,
    non_english_share,
    rating_disagreement,
    spearman,
    tender_share,
)
from support.libraries import analysis_config, film, library

CONFIG = analysis_config()
DRAMA = [{"id": 18, "name": "Drama"}]
HORROR = [{"id": 27, "name": "Horror"}]
DRAMA_HORROR = [{"id": 18, "name": "Drama"}, {"id": 27, "name": "Horror"}]


def test_average_ranks_share_ties():
    assert average_ranks([10, 20, 20, 30]) == [1, 2.5, 2.5, 4]


def test_spearman_is_missing_without_variation():
    assert spearman([1, 2, 3], [3, 2, 1]) == pytest.approx(-1)
    assert spearman([4, 4, 4], [1, 2, 3]) is None
    assert spearman([1], [1]) is None


def test_rn24_rn25_contrarian_uses_only_films_with_enough_votes():
    films = [film(index, vote_average=float(index), vote_count=500) for index in range(1, 6)]
    films.append(film(99, vote_average=1.0, vote_count=10))
    agreeing = library(films, ratings={index: index / 2 for index in range(1, 6)} | {99: 5.0})

    measurement = rating_disagreement(agreeing, CONFIG)

    assert measurement.sample_size == 5
    assert measurement.value == pytest.approx(0)


def test_rn21_era_patience_and_obscurity_use_only_features():
    films = [
        film(1, release_date="1960-01-01", runtime=90, vote_count=99),
        film(2, release_date="2000-01-01", runtime=120, vote_count=9_999),
        film(3, release_date="2020-01-01", runtime=10, vote_count=0),
    ]
    subject = library(films)

    assert median_release_year(subject, CONFIG).value == 1980
    assert median_runtime(subject, CONFIG).value == 105
    assert median_log_votes(subject, CONFIG).value == pytest.approx((2 + 4) / 2)
    assert median_log_votes(subject, CONFIG).sample_size == 2


def test_passport_share_of_non_english_features():
    films = [
        film(1, original_language="en"),
        film(2, original_language="ja"),
        film(3, original_language="fr"),
    ]

    measurement = non_english_share(library(films), CONFIG)

    assert measurement.value == pytest.approx(2 / 3)


def test_rn22_adrenaline_is_a_weighted_share():
    films = [film(1, genres=HORROR), film(2, genres=DRAMA_HORROR), film(3, genres=DRAMA), film(4, genres=[])]

    measurement = adrenaline_share(library(films), CONFIG)

    assert measurement.sample_size == 3
    assert measurement.value == pytest.approx(1.5 / 3)


def test_tenderness_looks_at_loved_films_and_falls_back_to_all():
    films = [film(1, genres=DRAMA), film(2, genres=HORROR), film(3, genres=DRAMA)]

    rated = tender_share(library(films, ratings={1: 4.5, 2: 4.0, 3: 2.0}), CONFIG)
    liked = tender_share(library(films, liked={3}), CONFIG)
    unrated = tender_share(library(films), CONFIG)

    assert rated.value == pytest.approx(0.5)
    assert liked.value == pytest.approx(1.0)
    assert unrated.value == pytest.approx(2 / 3)


def test_severity_is_the_mean_rating_of_features():
    films = [film(1), film(2), film(3, runtime=12)]

    measurement = mean_rating(library(films, ratings={1: 3.0, 2: 4.0, 3: 0.5}), CONFIG)

    assert measurement.value == pytest.approx(3.5)
    assert measurement.sample_size == 2


def test_loyalty_counts_films_by_directors_seen_three_times():
    director = {"cast": [], "crew": [{"id": 7, "name": "Autora", "gender": 1, "job": "Director"}]}
    other = {"cast": [], "crew": [{"id": 8, "name": "Outro", "gender": 2, "job": "Director"}]}
    films = [film(index, credits=director) for index in range(1, 4)] + [film(4, credits=other)]

    measurement = director_loyalty_share(library(films), CONFIG)

    assert measurement.value == pytest.approx(3 / 4)


def test_rn30_empty_library_has_no_values():
    empty = library([])

    for metric in (
        median_release_year,
        non_english_share,
        adrenaline_share,
        mean_rating,
        director_loyalty_share,
    ):
        assert metric(empty, CONFIG).value is None
    assert median_runtime(empty, CONFIG).sample_size == 0
