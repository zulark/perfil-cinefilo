from collections.abc import Callable, Iterable
from dataclasses import dataclass

from perfil_cinefilo.analysis.config import AnalysisConfig, DetectorSettings
from perfil_cinefilo.domain.finding import Finding, Theme
from perfil_cinefilo.domain.library import Library


@dataclass(frozen=True, slots=True)
class AnalysisContext:
    library: Library
    config: AnalysisConfig

    def settings(self, detector: str) -> DetectorSettings:
        return self.config.detectors[detector]

    def value(self, detector: str, name: str) -> float:
        return self.config.detectors[detector].value(name)


DetectorFunction = Callable[[AnalysisContext], Iterable[Finding]]


@dataclass(frozen=True, slots=True)
class Detector:
    # RN-50: função pura, declarada com o tema
    identifier: str
    theme: Theme
    function: DetectorFunction

    def run(self, context: AnalysisContext) -> list[Finding]:
        return list(self.function(context))
