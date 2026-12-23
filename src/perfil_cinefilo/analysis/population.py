import hashlib
import json
import math
import statistics
from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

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
class DetectorDistribution:
    # RN-52 e RN-58: fração da população em que o detector dispara e as magnitudes de quem disparou
    fire_rate: float
    fired: MetricDistribution | None

    def surprise(self, magnitude: float) -> float:
        position = self.fired.percentile(magnitude) if self.fired is not None else 0.5
        return (1 - self.fire_rate) + self.fire_rate * position


@dataclass(frozen=True, slots=True)
class ShareDistribution:
    # Fatia comum de um traço ou temperamento e o quanto as pessoas se afastam dela (desvio do logaritmo
    # da razão). Dois números bastam: o motor só precisa saber se a fatia de alguém se destaca
    typical: float
    spread: float
    sample_size: int

    def ratio(self, share: float, sample_size: int, shrinkage: float) -> float:
        # Com poucos filmes, a fatia é puxada para a comum: três slashers em cinquenta não são um vício
        shrunk = (share * sample_size + self.typical * shrinkage) / (sample_size + shrinkage)
        return shrunk / self.typical


@dataclass(frozen=True, slots=True)
class ShareSample:
    share: float
    sample_size: int


@dataclass(frozen=True, slots=True)
class Population:
    version: str
    profiles: int
    metrics: Mapping[str, MetricDistribution]
    detectors: Mapping[str, DetectorDistribution] = field(default_factory=lambda: {})
    temperaments: Mapping[str, ShareDistribution] = field(default_factory=lambda: {})
    traits: Mapping[str, ShareDistribution] = field(default_factory=lambda: {})


def distribution_of(values: Sequence[float]) -> MetricDistribution | None:
    if len(values) < MINIMUM_POPULATION:
        return None
    ordered = sorted(values)
    cut_points = statistics.quantiles(ordered, n=QUANTILE_COUNT - 1, method="inclusive")
    quantiles = (ordered[0], *cut_points, ordered[-1])
    return MetricDistribution(tuple(round(quantile, 6) for quantile in quantiles), len(values))


def share_distribution_of(samples: Sequence[ShareSample], shrinkage: float) -> ShareDistribution | None:
    if len(samples) < MINIMUM_POPULATION:
        return None
    typical = statistics.fmean(sample.share for sample in samples)
    if not typical:
        return None
    unscaled = ShareDistribution(typical, 1.0, len(samples))
    spread = statistics.pstdev(
        math.log(unscaled.ratio(sample.share, sample.sample_size, shrinkage)) for sample in samples
    )
    return ShareDistribution(round(typical, 6), round(spread, 6), len(samples))


def share_distributions(
    samples: Mapping[str, Sequence[ShareSample]], shrinkage: float
) -> dict[str, ShareDistribution]:
    return {
        name: distribution
        for name in sorted(samples)
        if (distribution := share_distribution_of(samples[name], shrinkage)) is not None
    }


def build_population(
    profiles: int,
    values: Mapping[str, Sequence[float]],
    detector_magnitudes: Mapping[str, Sequence[float]] | None = None,
    temperaments: Mapping[str, ShareDistribution] | None = None,
    traits: Mapping[str, ShareDistribution] | None = None,
) -> Population:
    metrics = {
        name: distribution
        for name in sorted(values)
        if (distribution := distribution_of(values[name])) is not None
    }
    # Uma magnitude por perfil que disparou (a maior, RN-52); quem não disparou entra só na taxa
    detectors = {
        name: DetectorDistribution(
            fire_rate=round(len(magnitudes) / profiles, 6) if profiles else 0.0,
            fired=distribution_of(magnitudes),
        )
        for name, magnitudes in sorted((detector_magnitudes or {}).items())
    }
    # A versão nasce do conteúdo: recalibrar com a mesma amostra dá a mesma versão (RN-35)
    temperaments, traits = temperaments or {}, traits or {}
    content = {
        "metrics": _metrics_mapping(metrics),
        "detectors": _detectors_mapping(detectors),
        "temperaments": _shares_mapping(temperaments),
        "traits": _shares_mapping(traits),
    }
    digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    return Population(
        version=digest,
        profiles=profiles,
        metrics=metrics,
        detectors=detectors,
        temperaments=temperaments,
        traits=traits,
    )


def population_to_mapping(population: Population) -> dict[str, Any]:
    # Só agregados: nenhum usuário nem linha por perfil (RN-84)
    return {
        "version": population.version,
        "profiles": population.profiles,
        "metrics": _metrics_mapping(population.metrics),
        "detectors": _detectors_mapping(population.detectors),
        "temperaments": _shares_mapping(population.temperaments),
        "traits": _shares_mapping(population.traits),
    }


def population_from_mapping(data: Mapping[str, Any]) -> Population:
    return Population(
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
        detectors={
            name: DetectorDistribution(
                fire_rate=float(detector["fire_rate"]),
                fired=_distribution_from_mapping(detector["fired"]) if detector.get("fired") else None,
            )
            for name, detector in data.get("detectors", {}).items()
        },
        temperaments=_shares_from_mapping(data.get("temperaments", {})),
        traits=_shares_from_mapping(data.get("traits", {})),
    )


def _shares_from_mapping(data: Mapping[str, Any]) -> dict[str, ShareDistribution]:
    return {
        name: ShareDistribution(
            typical=float(share["typical"]),
            spread=float(share["spread"]),
            sample_size=int(share["sample_size"]),
        )
        for name, share in data.items()
    }


def _shares_mapping(shares: Mapping[str, ShareDistribution]) -> dict[str, Any]:
    return {
        name: {"typical": share.typical, "spread": share.spread, "sample_size": share.sample_size}
        for name, share in sorted(shares.items())
    }


def _distribution_from_mapping(data: Mapping[str, Any]) -> MetricDistribution:
    return MetricDistribution(
        quantiles=tuple(float(value) for value in data["quantiles"]),
        sample_size=int(data["sample_size"]),
        provisional=bool(data.get("provisional", False)),
    )


def _detectors_mapping(detectors: Mapping[str, DetectorDistribution]) -> dict[str, Any]:
    return {
        name: {
            "fire_rate": detector.fire_rate,
            "fired": None if detector.fired is None else _metrics_mapping({"fired": detector.fired})["fired"],
        }
        for name, detector in sorted(detectors.items())
    }


def _metrics_mapping(metrics: Mapping[str, MetricDistribution]) -> dict[str, Any]:
    return {
        name: {
            "sample_size": distribution.sample_size,
            "provisional": distribution.provisional,
            "quantiles": list(distribution.quantiles),
        }
        for name, distribution in sorted(metrics.items())
    }
