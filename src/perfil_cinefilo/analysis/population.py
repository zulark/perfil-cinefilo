import hashlib
import json
import statistics
from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from perfil_cinefilo.domain.library import Mode

QUANTILE_COUNT = 101
MINIMUM_POPULATION = 2


@dataclass(frozen=True, slots=True)
class MetricDistribution:
    # RN-32: 101 quantis (0%, 1%, …, 100%) e o tamanho da amostra
    quantiles: tuple[float, ...]
    sample_size: int
    provisional: bool = False

    def percentile(self, value: float) -> float:
        lowest, highest = self.percentile_range(value)
        return (lowest + highest) / 2

    def percentile_range(self, value: float) -> tuple[float, float]:
        # Empate com vários quantis devolve a faixa inteira; fora do empate, os dois lados são iguais
        quantiles = self.quantiles
        if value < quantiles[0]:
            return 0.0, 0.0
        if value > quantiles[-1]:
            return 1.0, 1.0
        low, high = bisect_left(quantiles, value), bisect_right(quantiles, value)
        last = len(quantiles) - 1
        if low < high:
            return low / last, (high - 1) / last
        below, above = quantiles[low - 1], quantiles[low]
        position = (low - 1 + (value - below) / (above - below)) / last
        return position, position


@dataclass(frozen=True, slots=True)
class Population:
    mode: Mode
    version: str
    profiles: int
    metrics: Mapping[str, MetricDistribution]


def distribution_of(values: Sequence[float]) -> MetricDistribution | None:
    if len(values) < MINIMUM_POPULATION:
        return None
    ordered = sorted(values)
    cut_points = statistics.quantiles(ordered, n=QUANTILE_COUNT - 1, method="inclusive")
    quantiles = (ordered[0], *cut_points, ordered[-1])
    return MetricDistribution(tuple(round(quantile, 6) for quantile in quantiles), len(values))


def build_population(mode: Mode, profiles: int, values: Mapping[str, Sequence[float]]) -> Population:
    metrics = {
        name: distribution
        for name in sorted(values)
        if (distribution := distribution_of(values[name])) is not None
    }
    # A versão nasce do conteúdo: recalibrar com a mesma amostra dá a mesma versão (RN-35)
    digest = hashlib.sha256(
        json.dumps(_metrics_mapping(metrics), sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    return Population(mode=mode, version=f"{mode.value}-{digest}", profiles=profiles, metrics=metrics)


def population_to_mapping(population: Population) -> dict[str, Any]:
    # Só agregados: nenhum usuário nem linha por perfil (RN-84)
    return {
        "mode": population.mode.value,
        "version": population.version,
        "profiles": population.profiles,
        "metrics": _metrics_mapping(population.metrics),
    }


def population_from_mapping(data: Mapping[str, Any]) -> Population:
    return Population(
        mode=Mode(data["mode"]),
        version=str(data["version"]),
        profiles=int(data["profiles"]),
        metrics={
            name: MetricDistribution(
                quantiles=tuple(float(value) for value in metric["quantiles"]),
                sample_size=int(metric["sample_size"]),
                provisional=bool(metric.get("provisional", False)),
            )
            for name, metric in data["metrics"].items()
        },
    )


def _metrics_mapping(metrics: Mapping[str, MetricDistribution]) -> dict[str, Any]:
    return {
        name: {
            "sample_size": distribution.sample_size,
            "provisional": distribution.provisional,
            "quantiles": list(distribution.quantiles),
        }
        for name, distribution in sorted(metrics.items())
    }
