import statistics
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

from perfil_cinefilo.analysis.axes import measure_axes, population_values
from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.analysis.detectors.registry import DETECTORS
from perfil_cinefilo.analysis.engine import profile_of, run_detectors
from perfil_cinefilo.analysis.population import (
    Population,
    ShareSample,
    build_population,
    share_distributions,
)
from perfil_cinefilo.domain.library import Library
from perfil_cinefilo.domain.portrait import Portrait, Temperament

UNTITLED = "untitled"


@dataclass(frozen=True, slots=True)
class CalibrationResult:
    population: Population
    titles: Counter[str]
    eligible_counts: tuple[int, ...]
    selected_counts: tuple[int, ...] = ()
    # Temperamento que lidera e par em conflito de cada retrato; UNTITLED = sem conflito
    leaders: Counter[str] = field(default_factory=lambda: Counter[str]())
    conflicts: Counter[str] = field(default_factory=lambda: Counter[str]())

    @property
    def median_eligible(self) -> float:
        return statistics.median(self.eligible_counts) if self.eligible_counts else 0.0


def calibrate(libraries: Sequence[Library], config: AnalysisConfig) -> CalibrationResult:
    # RN-35: primeiro as métricas e as magnitudes, depois títulos e observações contra a população nova
    magnitudes: defaultdict[str, list[float]] = defaultdict(list)
    temperaments: defaultdict[str, list[ShareSample]] = defaultdict(list)
    traits: defaultdict[str, list[ShareSample]] = defaultdict(list)
    contexts = [AnalysisContext(library, config) for library in libraries]
    for context in contexts:
        tastes = context.tastes
        for temperament, share in tastes.temperament_shares.items():
            temperaments[temperament.value].append(ShareSample(share, tastes.classified_count))
        for trait in config.traits.definitions:
            share = tastes.trait_counts.get(trait, 0) / max(tastes.feature_count, 1)
            traits[trait].append(ShareSample(share, tastes.feature_count))
        strongest: dict[str, float] = {}
        for finding in run_detectors(context):
            # RN-52: cada pessoa entra com a maior magnitude de cada detector
            strongest[finding.detector] = max(
                strongest.get(finding.detector, finding.magnitude), finding.magnitude
            )
        for detector, magnitude in strongest.items():
            magnitudes[detector].append(magnitude)
    # Detector que nunca disparou entra com taxa zero, para o relatório apontar (RN-58)
    for detector in DETECTORS:
        magnitudes.setdefault(detector.identifier, [])
    population = build_population(
        len(libraries),
        population_values(measure_axes(library, config) for library in libraries),
        magnitudes,
        share_distributions(temperaments, config.temperaments.presence.shrinkage),
        share_distributions(traits, config.trait_presence.presence.shrinkage),
    )
    titles: Counter[str] = Counter()
    leaders: Counter[str] = Counter()
    conflicts: Counter[str] = Counter()
    eligible: list[int] = []
    selected: list[int] = []
    for context in contexts:
        profile = profile_of(context, population)
        main = profile.title.main
        titles[UNTITLED if main is None else f"{main.axis}.{main.pole.value}"] += 1
        leaders[_leader(profile.portrait).value] += 1
        conflicts[_conflict_key(profile.portrait)] += 1
        eligible.append(sum(1 for item in profile.candidates if item.eligible))
        selected.append(len(profile.selected))
    return CalibrationResult(
        population=population,
        titles=titles,
        eligible_counts=tuple(eligible),
        selected_counts=tuple(selected),
        leaders=leaders,
        conflicts=conflicts,
    )


def _leader(portrait: Portrait) -> Temperament:
    return max(portrait.temperaments, key=lambda reading: reading.level).temperament


def _conflict_key(portrait: Portrait) -> str:
    # O par não depende de quem ficou na frente: é ele que dá a persona
    if portrait.conflict is None:
        return UNTITLED
    sides = {portrait.conflict.first.temperament, portrait.conflict.second.temperament}
    return ".".join(temperament.value for temperament in Temperament if temperament in sides)
