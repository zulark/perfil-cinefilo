import math
from collections.abc import Mapping
from dataclasses import dataclass

from perfil_cinefilo.analysis.config import PresenceSettings
from perfil_cinefilo.analysis.population import ShareDistribution

SMALLEST_SHARE = 1e-6


@dataclass(frozen=True, slots=True)
class PresenceReading:
    # ratio: fatia da pessoa sobre a fatia comum; None sem população calibrada
    ratio: float | None
    level: float


def read_presences[Key](
    shares: Mapping[Key, float],
    sample_size: int,
    distributions: Mapping[Key, ShareDistribution],
    settings: PresenceSettings,
    size_weight: float = 0.0,
) -> dict[Key, PresenceReading]:
    # O nível mede o que é próprio da pessoa: quantos desvios a fatia dela está acima da comum.
    # Sem população, resta a fatia pura. Nos dois casos, o mais forte vale 1
    if not distributions:
        highest = max(shares.values(), default=0.0)
        return {
            key: PresenceReading(None, share / highest if highest else 0.0) for key, share in shares.items()
        }
    ratios: dict[Key, float] = {}
    scores: dict[Key, float] = {}
    for key, share in shares.items():
        distribution = distributions.get(key)
        ratio, score = 1.0, 0.0
        if distribution is not None and distribution.typical and distribution.spread:
            ratio = distribution.ratio(share, sample_size, settings.shrinkage)
            score = math.log(ratio) / distribution.spread
        ratios[key] = ratio
        scores[key] = score + size_weight * math.log(max(share, SMALLEST_SHARE))
    highest = max(scores.values(), default=0.0)
    return {
        key: PresenceReading(ratios[key], math.exp(settings.contrast * (scores[key] - highest)))
        for key in shares
    }
