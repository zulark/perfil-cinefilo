from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from perfil_cinefilo.analysis.axes import AxisReading, Pole
from perfil_cinefilo.analysis.calibration import UNTITLED, calibrate
from perfil_cinefilo.analysis.engine import build_profile
from perfil_cinefilo.analysis.metrics import Measurement
from perfil_cinefilo.analysis.population import (
    DetectorDistribution,
    MetricDistribution,
    population_to_mapping,
)
from perfil_cinefilo.analysis.scoring import score_finding, select_findings
from perfil_cinefilo.analysis.title import choose_title
from perfil_cinefilo.domain.finding import Finding, Intensity, ScoredFinding, Theme
from perfil_cinefilo.domain.portrait import Temperament
from support.libraries import analysis_config, cast, crew, film, library

CONFIG = analysis_config()


def reading(axis: str, percentile: float | None, tied: bool = False) -> AxisReading:
    return AxisReading(axis, "metric", Measurement(1.0, 20), 10, percentile, None, tied)


def test_rn52_surprise_puts_non_firers_below_everyone():
    distribution = DetectorDistribution(
        fire_rate=0.2, fired=MetricDistribution(tuple(float(value) for value in range(101)), 30)
    )

    assert distribution.surprise(-1) == pytest.approx(0.8)
    assert distribution.surprise(50) == pytest.approx(0.9)
    assert distribution.surprise(1_000) == pytest.approx(1.0)


def test_rn53_to_rn56_scoring():
    finding = Finding("oldest_film", Theme.TIME, 38, 40, cites_concrete=True)
    settings = CONFIG.detectors["oldest_film"]

    scored = score_finding(finding, settings, CONFIG.scoring, None)

    assert scored.provisional
    assert scored.surprise == settings.provisional_surprise
    assert scored.confidence == pytest.approx(40 / 50)
    assert scored.score == pytest.approx(scored.surprise * scored.confidence * 1.15)
    assert scored.eligible
    assert scored.intensity is Intensity.LIGHT


def scored_item(detector: str, theme: Theme, score: float, eligible: bool = True) -> ScoredFinding:
    return ScoredFinding(
        Finding(detector, theme, 1.0, 10), 0.9, 0.6, score, eligible, Intensity.MEDIUM, False
    )


@given(
    st.lists(
        st.tuples(
            st.sampled_from(["a", "b", "c", "d", "e", "f"]),
            st.sampled_from(list(Theme)),
            st.floats(0, 1),
            st.booleans(),
        ),
        max_size=60,
    )
)
def test_rn57_selection_limits(items: list[tuple[str, Theme, float, bool]]):
    scored = [scored_item(detector, theme, score, eligible) for detector, theme, score, eligible in items]

    chosen = select_findings(scored, CONFIG.scoring)

    assert len(chosen) <= CONFIG.scoring.maximum_findings
    assert all(item.eligible for item in chosen)
    assert len({item.finding.detector for item in chosen}) == len(chosen)
    for theme in Theme:
        assert sum(1 for item in chosen if item.finding.theme is theme) <= CONFIG.scoring.maximum_per_theme
    assert [item.score for item in chosen] == sorted((item.score for item in chosen), reverse=True)
    assert select_findings(list(reversed(scored)), CONFIG.scoring) == chosen


def test_rn42_title_and_complement_from_different_axes():
    readings = [reading("era", 0.05), reading("patience", 0.9), reading("adrenaline", 0.5)]

    title = choose_title(readings, CONFIG.title)

    assert title.main is not None and title.main.axis == "era" and title.main.pole is Pole.LOW
    assert title.complement is not None and title.complement.axis == "patience"


def test_rn40a_correlated_axes_never_pair_and_rn44a_excluded_axes_stay_out_of_the_title():
    readings = [
        reading("adrenaline", 0.99),
        reading("tenderness", 0.02),
        reading("loyalty", 0.995),
        reading("era", 0.8),
    ]
    settings = replace(CONFIG.title, excluded_axes=frozenset({"loyalty"}))

    title = choose_title(readings, settings)
    with_loyalty = choose_title(readings, replace(settings, excluded_axes=frozenset()))

    assert title.main is not None and title.main.axis == "adrenaline"
    assert title.complement is not None and title.complement.axis == "era"
    assert with_loyalty.main is not None and with_loyalty.main.axis == "loyalty"


def test_rn43_rn44_untitled_below_minimum_and_ties_follow_axis_order():
    assert choose_title([reading("era", 0.6), reading("patience", 0.4)], CONFIG.title).main is None
    tied = choose_title([reading("era", 0.1), reading("contrarian", 0.9)], CONFIG.title)
    assert tied.main is not None and tied.main.axis == "era"


def golden_library():
    # Biblioteca sintética fixa: um filme mudo e um longo, cada filme com a sua equipe
    def shelved(movie_id: int, year: int, runtime: int):
        credits = {"cast": cast(1_000 + movie_id), "crew": crew("Director", 2_000 + movie_id)}
        return film(
            movie_id, release_date=f"{year}-01-01", vote_count=20_000, runtime=runtime, credits=credits
        )

    films = [shelved(index, 1990 + index, 100) for index in range(1, 11)]
    films += [shelved(20, 1915, 80), shelved(21, 2005, 300)]
    ratings = {index: 3.5 for index in range(1, 11)} | {20: 4.5, 21: 1.0}
    return library(films, ratings=ratings)


def test_golden_profile_is_stable():
    profile = build_profile(golden_library(), CONFIG, None)

    # Sem população, a pontuação usa a surpresa provisória de cada detector (RN-52)
    assert [item.finding.detector for item in profile.selected] == ["longest_film", "oldest_film"]
    assert profile.selected[1].finding.slots["year"] == 1915
    assert profile.short
    assert profile.population_version is None
    assert profile.portrait.film_count == 12
    assert profile.portrait.timeline is not None
    assert profile.portrait.timeline.oldest.tmdb_id == 20


def test_rn35_calibration_is_deterministic_and_reports_the_profiles():
    libraries = [golden_library()] + [
        replace(golden_library(), ratings={index: 2.0 + index / 10 for index in range(1, 11)})
        for _ in range(3)
    ]

    first = calibrate(libraries, CONFIG)
    second = calibrate(list(reversed(libraries)), CONFIG)

    assert population_to_mapping(first.population) == population_to_mapping(second.population)
    assert sum(first.titles.values()) == 4
    assert set(first.titles) <= {UNTITLED} | {
        f"{definition.axis}.{pole.value}" for definition in CONFIG.axes for pole in Pole
    }
    assert sum(first.leaders.values()) == sum(first.conflicts.values()) == 4
    assert set(first.leaders) <= set(Temperament)
    assert len(first.selected_counts) == 4
    assert first.population.detectors["oldest_film"].fire_rate == 1.0
    assert first.population.detectors["silent_era"].fire_rate == 0.0
    assert first.population.detectors["highbrow_lowbrow"].fire_rate == 0.0
