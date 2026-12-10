from datetime import date

import pytest

from perfil_cinefilo.analysis.axes import Absence, Pole, read_axes, strongest_poles
from perfil_cinefilo.analysis.config import parse_analysis_config
from perfil_cinefilo.analysis.population import MetricDistribution, Population
from perfil_cinefilo.domain.library import FilmReference, Mode, RawLibrary, RawRating, RawViewing
from perfil_cinefilo.enrich.library import build_library
from support.libraries import analysis_config, film, library

CONFIG = analysis_config()


def population(**metrics: MetricDistribution) -> Population:
    return Population(mode=Mode.QUICK, version="quick-teste", profiles=100, metrics=metrics)


def linear(start: float, step: float) -> MetricDistribution:
    return MetricDistribution(tuple(start + step * index for index in range(101)), 100)


def test_config_lists_the_nine_axes_with_minimums_per_mode():
    assert [definition.axis for definition in CONFIG.axes] == [
        "contrarian",
        "era",
        "patience",
        "passport",
        "tenderness",
        "adrenaline",
        "obscurity",
        "severity",
        "loyalty",
    ]
    assert CONFIG.minimum_distinct_films == {Mode.QUICK: 10, Mode.COMPLETE: 50}
    assert parse_analysis_config(
        {
            "library": {"minimum_distinct_films": {"quick": 1, "complete": 2}},
            "world_rating": {"minimum_votes": 5},
            "tenderness": {"genres": [18], "minimum_rating": 4},
            "adrenaline": {"genres": [27]},
            "loyalty": {"director_minimum_films": 3},
            "movements": {"years_before_start": 2, "years_after_end": 5, "open_period_years": 20},
            "axes": {"era": {"metric": "median_release_year", "minimum": {"quick": 3, "complete": 4}}},
        }
    ).axes[0].minimum == {Mode.QUICK: 3, Mode.COMPLETE: 4}


def test_rn40_strength_and_pole_come_from_the_percentile():
    films = [film(index, release_date="1950-01-01") for index in range(12)]

    readings = read_axes(library(films), CONFIG, population(median_release_year=linear(1900, 1)))
    era = next(reading for reading in readings if reading.axis == "era")

    assert era.percentile == pytest.approx(0.5)
    assert era.strength == pytest.approx(0)
    old = read_axes(library(films), CONFIG, population(median_release_year=linear(1940, 0.8)))
    era = next(reading for reading in old if reading.axis == "era")
    assert era.pole is Pole.LOW
    assert era.strength == pytest.approx(abs(2 * (10 / 0.8 / 100) - 1))


def test_rn30_rn41_small_samples_and_uncalibrated_metrics_are_reported():
    readings = {reading.axis: reading for reading in read_axes(library([film(1)]), CONFIG, None)}

    assert readings["era"].absence is Absence.SMALL_SAMPLE
    assert readings["era"].strength is None
    big = {
        reading.axis: reading for reading in read_axes(library([film(i) for i in range(12)]), CONFIG, None)
    }
    assert big["era"].absence is Absence.NOT_CALIBRATED


def test_rn40_tie_with_the_median_has_no_strength():
    loyalty = MetricDistribution(tuple([0.0] * 60 + [index / 100 for index in range(1, 42)]), 100)
    films = [film(index, credits={"cast": [], "crew": []}) for index in range(25)]

    reading = next(
        reading
        for reading in read_axes(library(films), CONFIG, population(director_loyalty_share=loyalty))
        if reading.axis == "loyalty"
    )

    assert reading.measurement.value == 0
    assert reading.strength == 0
    assert strongest_poles([[reading]]) == {("loyalty", Pole.LOW): 1}


def test_rn14_rn20_library_keeps_known_distinct_films_and_counts_the_rest():
    stalker = FilmReference("Stalker", 1979, tmdb_id=1398)
    unknown = FilmReference("Sumiu", 2001, tmdb_id=5)
    without_id = FilmReference("Sem id", 2002)
    raw = RawLibrary(
        mode=Mode.QUICK,
        username="pessoa_teste",
        watched=(stalker, unknown, without_id),
        ratings=(RawRating(stalker, 4.5), RawRating(unknown, 1.0)),
        viewings=(
            RawViewing(stalker, date(2026, 1, 1), 4.0, False),
            RawViewing(stalker, date(2026, 2, 1), 4.5, True),
            RawViewing(unknown, date(2026, 3, 1), 1.0, False),
        ),
        reviews=(),
        watchlist=(),
        liked=(stalker,),
        favorites=(),
        unresolved_favorites=0,
    )

    result = build_library(raw, {1398: film(1398)})

    assert list(result.films) == [1398]
    assert result.ratings == {1398: 4.5}
    assert result.liked == {1398}
    assert len(result.viewings) == 2
    assert result.unmatched_count == 2
