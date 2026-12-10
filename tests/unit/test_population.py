import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from perfil_cinefilo.analysis.population import (
    MetricDistribution,
    build_population,
    distribution_of,
    population_from_mapping,
    population_to_mapping,
)
from perfil_cinefilo.domain.library import Mode


def test_rn32_distribution_keeps_101_quantiles_and_the_sample_size():
    distribution = distribution_of([float(value) for value in range(101)])

    assert distribution is not None
    assert len(distribution.quantiles) == 101
    assert distribution.quantiles[50] == 50
    assert distribution.sample_size == 101


def test_rn32_percentile_interpolates_between_quantiles():
    distribution = distribution_of([float(value) for value in range(101)])
    assert distribution is not None

    assert distribution.percentile(25.5) == pytest.approx(0.255)
    assert distribution.percentile(-1) == 0
    assert distribution.percentile(1_000) == 1


def test_rn32_mass_tie_lands_in_the_middle_of_its_range():
    distribution = distribution_of([0.0] * 60 + [float(value) for value in range(1, 41)])
    assert distribution is not None

    lowest, highest = distribution.percentile_range(0.0)

    assert lowest == 0
    assert highest == pytest.approx(0.59, abs=0.01)
    assert distribution.percentile(0.0) == pytest.approx(0.295, abs=0.01)


def test_constant_metric_puts_everyone_in_the_middle():
    distribution = MetricDistribution(tuple([3.0] * 101), 50)

    assert distribution.percentile(3.0) == 0.5


def test_single_value_is_not_a_population():
    assert distribution_of([1.0]) is None


@given(st.lists(st.floats(min_value=-1e6, max_value=1e6), min_size=2, max_size=60), st.floats(-2e6, 2e6))
def test_percentile_is_always_between_zero_and_one(values: list[float], probe: float):
    distribution = distribution_of(values)
    assert distribution is not None

    assert 0 <= distribution.percentile(probe) <= 1


def test_rn35_rn84_population_is_aggregates_only_and_versioned_by_content():
    values = {"median_runtime": [90.0, 100.0, 110.0], "mean_rating": [3.0, 3.5]}
    population = build_population(Mode.QUICK, 3, values)
    same = build_population(Mode.QUICK, 3, {name: list(reversed(items)) for name, items in values.items()})
    other = build_population(Mode.QUICK, 3, {"median_runtime": [90.0, 100.0, 111.0]})

    mapping = population_to_mapping(population)

    assert population.version == same.version != other.version
    assert set(mapping) == {"mode", "version", "profiles", "metrics", "detectors"}
    assert population_from_mapping(json.loads(json.dumps(mapping))) == population
