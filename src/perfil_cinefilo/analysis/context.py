from dataclasses import dataclass
from functools import cached_property

from perfil_cinefilo.analysis.affection import Affection, read_affection
from perfil_cinefilo.analysis.config import AnalysisConfig, DetectorSettings
from perfil_cinefilo.analysis.people import Presence, rank_cast, rank_presences
from perfil_cinefilo.analysis.tastes import Tastes, read_tastes
from perfil_cinefilo.domain.film import CreditRole, Film
from perfil_cinefilo.domain.library import Library


@dataclass(frozen=True)
class AnalysisContext:
    # O que o retrato e os detectores usam em comum é calculado uma vez por biblioteca
    library: Library
    config: AnalysisConfig

    def settings(self, detector: str) -> DetectorSettings:
        return self.config.detectors[detector]

    def value(self, detector: str, name: str) -> float:
        return self.config.detectors[detector].value(name)

    @cached_property
    def features(self) -> tuple[Film, ...]:
        return tuple(self.library.feature_films())

    @cached_property
    def tastes(self) -> Tastes:
        return read_tastes(self.features, self.config)

    @cached_property
    def affection(self) -> Affection:
        return read_affection(self.library, self.config.affection)

    @cached_property
    def directors(self) -> tuple[Presence, ...]:
        return self._presences(CreditRole.DIRECTOR)

    @cached_property
    def writers(self) -> tuple[Presence, ...]:
        return self._presences(CreditRole.WRITER)

    @cached_property
    def cinematographers(self) -> tuple[Presence, ...]:
        return self._presences(CreditRole.CINEMATOGRAPHER)

    @cached_property
    def composers(self) -> tuple[Presence, ...]:
        return self._presences(CreditRole.COMPOSER)

    @cached_property
    def cast(self) -> tuple[Presence, ...]:
        return rank_cast(self.features, self.library.ratings, self.config.people)

    def _presences(self, role: CreditRole) -> tuple[Presence, ...]:
        return rank_presences(self.features, role, self.library.ratings)
