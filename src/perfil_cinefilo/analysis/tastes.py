from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.portrait import Temperament


@dataclass(frozen=True, slots=True)
class FilmTaste:
    # Traços do filme (com o número de pistas) e a divisão dele entre temperamentos, que soma 1
    traits: Mapping[str, int]
    temperaments: Mapping[Temperament, float]


@dataclass(frozen=True, slots=True)
class Tastes:
    by_film: Mapping[int, FilmTaste]
    feature_count: int
    trait_counts: Mapping[str, int]
    temperament_counts: Mapping[Temperament, int]
    temperament_shares: Mapping[Temperament, float]
    # Longas com algum temperamento reconhecido: a amostra das fatias
    classified_count: int


def film_taste(film: Film, config: AnalysisConfig) -> FilmTaste:
    traits = config.traits.traits_of(film)
    evidence: defaultdict[Temperament, float] = defaultdict(float)
    for trait in traits:
        definition = config.traits.definitions[trait]
        evidence[definition.temperament] += definition.weight
    settings = config.temperaments
    for genre in film.genres:
        if (temperament := settings.genres.get(genre)) is not None:
            evidence[temperament] += settings.genre_weight
    if not evidence:
        # Drama e suspense aparecem em tudo: só contam quando não há mais nada que diga o que o filme é
        for genre in film.genres:
            if (temperament := settings.last_resort_genres.get(genre)) is not None:
                evidence[temperament] += settings.genre_weight
    # RN-22: o filme soma 1 no total, não importa quantas keywords tenha
    total = sum(evidence.values())
    return FilmTaste(
        traits=traits,
        temperaments={
            temperament: evidence[temperament] / total for temperament in Temperament if evidence[temperament]
        }
        if total
        else {},
    )


def read_tastes(features: Sequence[Film], config: AnalysisConfig) -> Tastes:
    by_film = {film.tmdb_id: film_taste(film, config) for film in features}
    trait_counts: Counter[str] = Counter()
    temperament_counts: Counter[Temperament] = Counter()
    weights: defaultdict[Temperament, float] = defaultdict(float)
    classified = 0
    for taste in by_film.values():
        trait_counts.update(taste.traits.keys())
        temperament_counts.update(taste.temperaments.keys())
        classified += bool(taste.temperaments)
        for temperament, weight in taste.temperaments.items():
            weights[temperament] += weight
    return Tastes(
        by_film=by_film,
        feature_count=len(features),
        trait_counts=trait_counts,
        temperament_counts=temperament_counts,
        temperament_shares={
            temperament: weights[temperament] / classified if classified else 0.0
            for temperament in Temperament
        },
        classified_count=classified,
    )
