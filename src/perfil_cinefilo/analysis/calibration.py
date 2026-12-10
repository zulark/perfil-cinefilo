import statistics
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from perfil_cinefilo.analysis.axes import measure_axes, population_values
from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.analysis.detectors.registry import DETECTORS
from perfil_cinefilo.analysis.engine import build_profile, run_detectors
from perfil_cinefilo.analysis.population import Population, build_population
from perfil_cinefilo.domain.library import Library, Mode

UNTITLED = "untitled"


@dataclass(frozen=True, slots=True)
class CalibrationResult:
    population: Population
    titles: Counter[str]
    eligible_counts: tuple[int, ...]

    @property
    def median_eligible(self) -> float:
        return statistics.median(self.eligible_counts) if self.eligible_counts else 0.0


def calibrate(libraries: Sequence[Library], config: AnalysisConfig, mode: Mode) -> CalibrationResult:
    # RN-35: primeiro as métricas e as magnitudes, depois títulos e observações contra a população nova
    magnitudes: defaultdict[str, list[float]] = defaultdict(list)
    for library in libraries:
        strongest: dict[str, float] = {}
        for finding in run_detectors(library, config):
            # RN-52: cada pessoa entra com a maior magnitude de cada detector
            strongest[finding.detector] = max(
                strongest.get(finding.detector, finding.magnitude), finding.magnitude
            )
        for detector, magnitude in strongest.items():
            magnitudes[detector].append(magnitude)
    # Detector do modo que nunca disparou entra com taxa zero, para o relatório apontar (RN-58)
    for detector in DETECTORS:
        if mode in detector.modes:
            magnitudes.setdefault(detector.identifier, [])
    population = build_population(
        mode,
        len(libraries),
        population_values(measure_axes(library, config) for library in libraries),
        magnitudes,
    )
    titles: Counter[str] = Counter()
    eligible: list[int] = []
    for library in libraries:
        profile = build_profile(library, config, population)
        main = profile.title.main
        titles[UNTITLED if main is None else f"{main.axis}.{main.pole.value}"] += 1
        eligible.append(sum(1 for item in profile.candidates if item.eligible))
    return CalibrationResult(population=population, titles=titles, eligible_counts=tuple(eligible))
