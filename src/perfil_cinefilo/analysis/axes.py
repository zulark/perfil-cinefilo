from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.analysis.metrics import METRICS, Measurement
from perfil_cinefilo.analysis.population import Population
from perfil_cinefilo.domain.library import Library


class Pole(StrEnum):
    LOW = "low"
    HIGH = "high"


class Absence(StrEnum):
    SMALL_SAMPLE = "small_sample"
    NOT_CALIBRATED = "not_calibrated"


@dataclass(frozen=True, slots=True)
class AxisReading:
    axis: str
    metric: str
    measurement: Measurement
    minimum: int
    percentile: float | None
    absence: Absence | None
    tied_with_median: bool = False

    @property
    def strength(self) -> float | None:
        # RN-40: força do polo = |2p - 1|; empatar com a mediana não diz nada sobre a pessoa
        if self.percentile is None:
            return None
        return 0.0 if self.tied_with_median else abs(2 * self.percentile - 1)

    @property
    def pole(self) -> Pole | None:
        if self.percentile is None:
            return None
        return Pole.HIGH if self.percentile >= 0.5 else Pole.LOW


def measure_axes(library: Library, config: AnalysisConfig) -> dict[str, Measurement]:
    # RN-30: abaixo da amostra mínima do modo, o eixo fica sem valor
    measurements: dict[str, Measurement] = {}
    for definition in config.axes:
        measurement = METRICS[definition.metric](library, config)
        if measurement.sample_size < definition.minimum[library.mode]:
            measurement = Measurement(None, measurement.sample_size)
        measurements[definition.metric] = measurement
    return measurements


def read_axes(library: Library, config: AnalysisConfig, population: Population | None) -> list[AxisReading]:
    measurements = measure_axes(library, config)
    readings: list[AxisReading] = []
    for definition in config.axes:
        measurement = measurements[definition.metric]
        distribution = population.metrics.get(definition.metric) if population else None
        absence: Absence | None = None
        percentile: float | None = None
        tied_with_median = False
        if measurement.value is None:
            absence = Absence.SMALL_SAMPLE
        elif distribution is None:
            absence = Absence.NOT_CALIBRATED
        else:
            lowest, highest = distribution.percentile_range(measurement.value)
            percentile = (lowest + highest) / 2
            tied_with_median = lowest < highest and lowest <= 0.5 <= highest
        readings.append(
            AxisReading(
                axis=definition.axis,
                metric=definition.metric,
                measurement=measurement,
                minimum=definition.minimum[library.mode],
                percentile=percentile,
                absence=absence,
                tied_with_median=tied_with_median,
            )
        )
    return readings


def population_values(measurements: Iterable[Mapping[str, Measurement]]) -> dict[str, list[float]]:
    values: dict[str, list[float]] = {}
    for profile in measurements:
        for metric, measurement in profile.items():
            if measurement.value is not None:
                values.setdefault(metric, []).append(measurement.value)
    return values


def strongest_poles(profiles: Iterable[Sequence[AxisReading]]) -> Counter[tuple[str, Pole]]:
    # Relatório de calibração: qual polo seria o mais forte de cada perfil
    tally: Counter[tuple[str, Pole]] = Counter()
    for readings in profiles:
        candidates = [
            reading for reading in readings if reading.strength is not None and reading.pole is not None
        ]
        if candidates:
            strongest = max(candidates, key=lambda reading: (reading.strength or 0.0, reading.axis))
            assert strongest.pole is not None
            tally[(strongest.axis, strongest.pole)] += 1
    return tally
