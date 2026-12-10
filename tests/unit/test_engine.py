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
from perfil_cinefilo.domain.library import Mode
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.texts.findings import render_finding
from perfil_cinefilo.texts.messages import load_messages
from support.libraries import analysis_config, film, library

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

    title = choose_title(readings, CONFIG.title, Mode.QUICK)

    assert title.main is not None and title.main.axis == "era" and title.main.pole is Pole.LOW
    assert title.complement is not None and title.complement.axis == "patience"


def test_rn40a_correlated_axes_never_pair_and_rn44a_loyalty_stays_out_in_quick_mode():
    readings = [
        reading("adrenaline", 0.99),
        reading("tenderness", 0.02),
        reading("loyalty", 0.995),
        reading("era", 0.8),
    ]

    title = choose_title(readings, CONFIG.title, Mode.QUICK)
    complete = choose_title(readings, CONFIG.title, Mode.COMPLETE)

    assert title.main is not None and title.main.axis == "adrenaline"
    assert title.complement is not None and title.complement.axis == "era"
    assert complete.main is not None and complete.main.axis == "loyalty"


def test_rn43_rn44_untitled_below_minimum_and_ties_follow_axis_order():
    assert (
        choose_title([reading("era", 0.6), reading("patience", 0.4)], CONFIG.title, Mode.QUICK).main is None
    )
    tied = choose_title([reading("era", 0.1), reading("contrarian", 0.9)], CONFIG.title, Mode.QUICK)
    assert tied.main is not None and tied.main.axis == "era"


def golden_library():
    # Biblioteca sintética fixa: um filme mudo, um longo e uma heresia contra um clássico
    films = [
        film(index, release_date=f"{1990 + index}-01-01", vote_count=20_000, vote_average=7.0, runtime=100)
        for index in range(1, 11)
    ]
    films += [
        film(20, release_date="1920-01-01", vote_count=8_000, vote_average=7.8, runtime=80),
        film(21, release_date="2005-01-01", vote_count=90_000, vote_average=8.6, runtime=250),
    ]
    ratings = {index: 3.5 for index in range(1, 11)} | {20: 4.5, 21: 1.0}
    return library(films, ratings=ratings)


def test_golden_profile_is_stable():
    profile = build_profile(golden_library(), CONFIG, None)
    messages = load_messages(Locale.PORTUGUESE)

    # RN-57: longest_film e personal_heresy empatam na pontuação; vale a ordem alfabética
    assert [item.finding.detector for item in profile.selected] == [
        "longest_film",
        "personal_heresy",
        "oldest_film",
    ]
    assert render_finding(profile.selected[1].finding, messages) == (
        "★ pra Stalker (Brasil), que o mundo avalia com 8,6. Alguém precisava ter coragem."
    )
    assert profile.short
    assert profile.population_version is None


def test_rn35_calibration_is_deterministic_and_reports_titles():
    libraries = [golden_library()] + [
        replace(golden_library(), ratings={index: 2.0 + index / 10 for index in range(1, 11)})
        for _ in range(3)
    ]

    first = calibrate(libraries, CONFIG, Mode.QUICK)
    second = calibrate(list(reversed(libraries)), CONFIG, Mode.QUICK)

    assert population_to_mapping(first.population) == population_to_mapping(second.population)
    assert sum(first.titles.values()) == 4
    assert set(first.titles) <= {UNTITLED} | {
        f"{definition.axis}.{pole.value}" for definition in CONFIG.axes for pole in Pole
    }
    assert first.population.detectors["oldest_film"].fire_rate == 1.0
    assert first.population.detectors["silent_era"].fire_rate == 0.0
    assert "highbrow_lowbrow" not in first.population.detectors
