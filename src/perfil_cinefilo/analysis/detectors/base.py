import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.finding import Finding, Theme

DetectorFunction = Callable[[AnalysisContext], Iterable[Finding]]


@dataclass(frozen=True, slots=True)
class Detector:
    # RN-50: função pura, declarada com o tema
    identifier: str
    theme: Theme
    function: DetectorFunction

    def run(self, context: AnalysisContext) -> list[Finding]:
        return list(self.function(context))


def breadth(count: int, features: int) -> float:
    # RN-58c: tamanho que não cresce só com a biblioteca, a contagem sobre a raiz do total
    return count / math.sqrt(features) if features else 0.0


def loved_first(context: AnalysisContext, films: Iterable[Film]) -> tuple[int, ...]:
    # A tela mostra só os primeiros filmes da evidência: os mais amados vêm antes
    return tuple(film.tmdb_id for film in context.affection.ranked(films))
