from dataclasses import dataclass

from perfil_cinefilo.analysis.axes import AxisReading, read_axes
from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.analysis.detectors.base import Detector
from perfil_cinefilo.analysis.detectors.registry import DETECTORS
from perfil_cinefilo.analysis.population import Population
from perfil_cinefilo.analysis.portrait import portrait_of
from perfil_cinefilo.analysis.scoring import score_findings, select_findings
from perfil_cinefilo.analysis.title import Title, choose_title
from perfil_cinefilo.domain.finding import Finding, ScoredFinding
from perfil_cinefilo.domain.library import Library
from perfil_cinefilo.domain.portrait import Portrait


@dataclass(frozen=True, slots=True)
class Profile:
    library: Library
    readings: tuple[AxisReading, ...]
    title: Title
    portrait: Portrait
    candidates: tuple[ScoredFinding, ...]
    selected: tuple[ScoredFinding, ...]
    short: bool
    population_version: str | None


def run_detectors(context: AnalysisContext, detectors: tuple[Detector, ...] = DETECTORS) -> list[Finding]:
    return [finding for detector in detectors for finding in detector.run(context)]


def build_profile(library: Library, config: AnalysisConfig, population: Population | None) -> Profile:
    return profile_of(AnalysisContext(library, config), population)


def profile_of(context: AnalysisContext, population: Population | None) -> Profile:
    # Seção 7 da arquitetura: métricas, percentis, retrato, detectores, pontuação e seleção
    library, config = context.library, context.config
    readings = tuple(read_axes(library, config, population))
    title = choose_title(readings, config.title)
    candidates = tuple(score_findings(run_detectors(context), config.detectors, config.scoring, population))
    selected = tuple(select_findings(candidates, config.scoring))
    return Profile(
        library=library,
        readings=readings,
        title=title,
        portrait=portrait_of(context, readings, population),
        candidates=candidates,
        selected=selected,
        # RN-59
        short=len([item for item in candidates if item.eligible]) < config.scoring.short_profile_below,
        population_version=population.version if population else None,
    )
