import math
import statistics
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from perfil_cinefilo.analysis.breakdowns import weighted_counts
from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.domain.library import Library


@dataclass(frozen=True, slots=True)
class Measurement:
    # RN-30: o valor vem com o tamanho da amostra; None quando não dá para medir
    value: float | None
    sample_size: int


MetricFunction = Callable[[Library, AnalysisConfig], Measurement]


def rating_disagreement(library: Library, config: AnalysisConfig) -> Measurement:
    # Eixo do contra: 1 menos o Spearman entre a nota da pessoa (vezes 2, RN-25) e a do mundo (RN-24)
    pairs = [
        (rating * 2, film.vote_average)
        for film, rating in library.rated_features()
        if film.vote_average is not None and film.vote_count >= config.world_rating_minimum_votes
    ]
    correlation = spearman([person for person, _ in pairs], [world for _, world in pairs])
    return Measurement(None if correlation is None else 1 - correlation, len(pairs))


def median_release_year(library: Library, config: AnalysisConfig) -> Measurement:
    years = [film.release_year for film in library.feature_films() if film.release_year is not None]
    return Measurement(statistics.median(years) if years else None, len(years))


def median_runtime(library: Library, config: AnalysisConfig) -> Measurement:
    runtimes = [film.runtime for film in library.feature_films() if film.runtime]
    return Measurement(statistics.median(runtimes) if runtimes else None, len(runtimes))


def non_english_share(library: Library, config: AnalysisConfig) -> Measurement:
    languages = [film.original_language for film in library.feature_films() if film.original_language]
    if not languages:
        return Measurement(None, 0)
    return Measurement(sum(1 for language in languages if language != "en") / len(languages), len(languages))


def tender_share(library: Library, config: AnalysisConfig) -> Measurement:
    # Entre os longas de nota alta ou curtidos; sem notas nem curtidas, entre todos os longas
    features = library.feature_films()
    if library.ratings or library.liked:
        features = [
            film
            for film in features
            if film.tmdb_id in library.liked
            or library.ratings.get(film.tmdb_id, 0) >= config.tender_minimum_rating
        ]
    return _genre_share([film.genres for film in features], config.tender_genres)


def adrenaline_share(library: Library, config: AnalysisConfig) -> Measurement:
    return _genre_share([film.genres for film in library.feature_films()], config.adrenaline_genres)


def median_log_votes(library: Library, config: AnalysisConfig) -> Measurement:
    # RN-41a: estreias recentes ainda estão juntando votos e ficam de fora
    reference = library.reference_year()
    cutoff = None if reference is None else reference - config.obscurity_exclude_recent_years + 1
    features = [
        film
        for film in library.feature_films()
        if cutoff is None or film.release_year is None or film.release_year < cutoff
    ]
    values = [math.log10(film.vote_count + 1) for film in features]
    return Measurement(statistics.median(values) if values else None, len(values))


def mean_rating(library: Library, config: AnalysisConfig) -> Measurement:
    ratings = [rating for _, rating in library.rated_features()]
    return Measurement(statistics.fmean(ratings) if ratings else None, len(ratings))


def director_loyalty_share(library: Library, config: AnalysisConfig) -> Measurement:
    features = library.feature_films()
    if not features:
        return Measurement(None, 0)
    films_per_director = Counter(person.tmdb_id for film in features for person in set(film.directors))
    loyal = sum(
        1
        for film in features
        if any(
            films_per_director[person.tmdb_id] >= config.loyalty_director_minimum_films
            for person in film.directors
        )
    )
    return Measurement(loyal / len(features), len(features))


METRICS: dict[str, MetricFunction] = {
    "rating_disagreement": rating_disagreement,
    "median_release_year": median_release_year,
    "median_runtime": median_runtime,
    "non_english_share": non_english_share,
    "tender_share": tender_share,
    "adrenaline_share": adrenaline_share,
    "median_log_votes": median_log_votes,
    "mean_rating": mean_rating,
    "director_loyalty_share": director_loyalty_share,
}


def spearman(first: Sequence[float], second: Sequence[float]) -> float | None:
    # Postos médios para empates; sem variação em uma das séries, a correlação não existe
    if len(first) != len(second) or len(first) < 2:
        return None
    first_ranks, second_ranks = average_ranks(first), average_ranks(second)
    first_mean, second_mean = statistics.fmean(first_ranks), statistics.fmean(second_ranks)
    covariance = sum(
        (a - first_mean) * (b - second_mean) for a, b in zip(first_ranks, second_ranks, strict=True)
    )
    first_spread = math.sqrt(sum((a - first_mean) ** 2 for a in first_ranks))
    second_spread = math.sqrt(sum((b - second_mean) ** 2 for b in second_ranks))
    if first_spread == 0 or second_spread == 0:
        return None
    return covariance / (first_spread * second_spread)


def average_ranks(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        for position in range(start, end + 1):
            ranks[order[position]] = (start + end) / 2 + 1
        start = end + 1
    return ranks


def _genre_share(groups: Sequence[Sequence[int]], wanted: frozenset[int]) -> Measurement:
    # RN-22: fatia ponderada, cada filme com gênero soma 1 no total
    with_genres = [group for group in groups if group]
    if not with_genres:
        return Measurement(None, 0)
    weights = weighted_counts(with_genres)
    return Measurement(sum(weights.get(genre, 0.0) for genre in wanted) / len(with_genres), len(with_genres))
