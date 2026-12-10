from collections.abc import Callable, Iterable
from dataclasses import dataclass

from perfil_cinefilo.analysis.config import AnalysisConfig, DetectorSettings
from perfil_cinefilo.domain.finding import Finding, Theme
from perfil_cinefilo.domain.library import Library, Mode


@dataclass(frozen=True, slots=True)
class AnalysisContext:
    library: Library
    config: AnalysisConfig

    @property
    def mode(self) -> Mode:
        return self.library.mode

    def settings(self, detector: str) -> DetectorSettings:
        return self.config.detectors[detector]

    def value(self, detector: str, name: str) -> float:
        return self.config.detectors[detector].value(name, self.library.mode)


DetectorFunction = Callable[[AnalysisContext], Iterable[Finding]]


@dataclass(frozen=True, slots=True)
class Detector:
    # RN-50: função pura, declarada com tema e modos (RN-07)
    identifier: str
    theme: Theme
    modes: frozenset[Mode]
    function: DetectorFunction

    def run(self, context: AnalysisContext) -> list[Finding]:
        if context.mode not in self.modes:
            return []
        return list(self.function(context))


BOTH_MODES = frozenset(Mode)
