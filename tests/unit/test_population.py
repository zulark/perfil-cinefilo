import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from perfil_cinefilo.analysis.population import (
    MetricDistribution,
    ShareDistribution,
    ShareSample,
    build_population,
    distribution_of,
    population_from_mapping,
    population_to_mapping,
    share_distribution_of,
)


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
    population = build_population(3, values)
    same = build_population(3, {name: list(reversed(items)) for name, items in values.items()})
    other = build_population(3, {"median_runtime": [90.0, 100.0, 111.0]})

    mapping = population_to_mapping(population)

    assert population.version == same.version != other.version
    assert set(mapping) == {"version", "profiles", "metrics", "detectors", "temperaments", "traits"}
    assert population_from_mapping(json.loads(json.dumps(mapping))) == population


def test_rn32a_rn84_shares_keep_only_the_typical_share_and_the_spread():
    samples = [ShareSample(0.1, 500), ShareSample(0.2, 500), ShareSample(0.3, 500)]

    distribution = share_distribution_of(samples, shrinkage=50)

    assert distribution is not None
    assert distribution == share_distribution_of(samples[::-1], shrinkage=50)
    assert distribution.typical == pytest.approx(0.2)
    assert distribution.spread > 0
    assert distribution.sample_size == 3
    population = build_population(3, {}, traits={"slashers": distribution})
    assert population.version != build_population(3, {}).version
    mapping = json.loads(json.dumps(population_to_mapping(population)))
    assert mapping["traits"]["slashers"].keys() == {"typical", "spread", "sample_size"}
    assert population_from_mapping(mapping) == population


def test_rn32a_shares_nobody_has_are_not_a_distribution():
    assert share_distribution_of([ShareSample(0.0, 100)] * 5, shrinkage=50) is None
    assert share_distribution_of([ShareSample(0.2, 100)], shrinkage=50) is None


def test_rn47c_small_samples_are_pulled_to_the_typical_share():
    distribution = ShareDistribution(typical=0.1, spread=0.5, sample_size=100)

    assert distribution.ratio(0.4, 10, shrinkage=50) < distribution.ratio(0.4, 1_000, shrinkage=50) < 4
    assert distribution.ratio(0.1, 10, shrinkage=50) == pytest.approx(1)


def test_rn35_a_population_saved_before_the_portrait_still_loads():
    old = {"version": "antiga", "profiles": 2, "metrics": {}, "detectors": {}}

    population = population_from_mapping(old)

    assert population.temperaments == {} and population.traits == {}
