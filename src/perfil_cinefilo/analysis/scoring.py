from collections import Counter
from collections.abc import Iterable, Mapping

from perfil_cinefilo.analysis.config import DetectorSettings, ScoringSettings
from perfil_cinefilo.analysis.population import Population
from perfil_cinefilo.domain.finding import Finding, Intensity, ScoredFinding


def score_finding(
    finding: Finding, settings: DetectorSettings, scoring: ScoringSettings, population: Population | None
) -> ScoredFinding:
    distribution = population.detectors.get(finding.detector) if population else None
    # RN-52: sem população calibrada vale a surpresa provisória do detector
    surprise = distribution.surprise(finding.magnitude) if distribution else settings.provisional_surprise
    # RN-53
    confidence = finding.sample_size / (finding.sample_size + settings.k) if finding.sample_size > 0 else 0.0
    # RN-54
    bonus = scoring.specificity_bonus if finding.cites_concrete else 1.0
    return ScoredFinding(
        finding=finding,
        surprise=surprise,
        confidence=confidence,
        score=surprise * confidence * bonus,
        eligible=surprise >= scoring.eligible_surprise and confidence >= scoring.eligible_confidence,
        intensity=_intensity(surprise, scoring),
        provisional=distribution is None,
    )


def score_findings(
    findings: Iterable[Finding],
    detectors: Mapping[str, DetectorSettings],
    scoring: ScoringSettings,
    population: Population | None,
) -> list[ScoredFinding]:
    scored = [
        score_finding(finding, detectors[finding.detector], scoring, population) for finding in findings
    ]
    return sorted(scored, key=_order)


def select_findings(scored: Iterable[ScoredFinding], scoring: ScoringSettings) -> list[ScoredFinding]:
    # RN-57: gulosa por pontuação, 1 por detector e no máximo 2 por tema
    chosen: list[ScoredFinding] = []
    detectors: set[str] = set()
    themes: Counter[str] = Counter()
    for item in sorted(scored, key=_order):
        finding = item.finding
        if not item.eligible or finding.detector in detectors:
            continue
        if themes[finding.theme] >= scoring.maximum_per_theme:
            continue
        chosen.append(item)
        detectors.add(finding.detector)
        themes[finding.theme] += 1
        if len(chosen) == scoring.maximum_findings:
            break
    return chosen


def _intensity(surprise: float, scoring: ScoringSettings) -> Intensity:
    # RN-56
    if surprise >= scoring.strong_surprise:
        return Intensity.STRONG
    if surprise >= scoring.medium_surprise:
        return Intensity.MEDIUM
    return Intensity.LIGHT


def _order(item: ScoredFinding) -> tuple[float, str, float, str, tuple[int, ...]]:
    # Empate: id do detector em ordem alfabética, depois a maior magnitude, o tema e a evidência
    finding = item.finding
    return (-item.score, finding.detector, -finding.magnitude, finding.theme.value, finding.evidence)
