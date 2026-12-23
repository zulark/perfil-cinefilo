import statistics
from collections import Counter, defaultdict
from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from perfil_cinefilo.analysis.movements import MovementRule, movements_of
from perfil_cinefilo.domain.film import Film, Person, WikidataEntity


@dataclass(frozen=True, slots=True)
class Breakdown:
    feature_count: int
    short_count: int
    median_year: float | None
    median_runtime: float | None
    genres: dict[int, float]
    decades: dict[int, int]
    countries: dict[str, float]
    languages: dict[str, int]
    directors: dict[Person, int]
    movements: dict[WikidataEntity, int]
    awards: dict[WikidataEntity, int]
    with_wikidata: int


def weighted_counts[Key: Hashable](groups: Iterable[Sequence[Key]]) -> dict[Key, float]:
    # RN-22: em fatias, um filme com n valores conta 1/n para cada
    totals: defaultdict[Key, float] = defaultdict(float)
    for group in groups:
        unique = list(dict.fromkeys(group))
        for key in unique:
            totals[key] += 1 / len(unique)
    return dict(totals)


def presence_counts[Key: Hashable](groups: Iterable[Sequence[Key]]) -> dict[Key, int]:
    # RN-22: em presença, o filme conta inteiro para cada valor
    totals: Counter[Key] = Counter()
    for group in groups:
        totals.update(set(group))
    return dict(totals)


def decade_of(year: int) -> int:
    return year - year % 10


def home_decade(film_counts: Mapping[int, int]) -> int:
    # A década com mais filmes; no empate, a mais antiga
    return min(film_counts, key=lambda decade: (-film_counts[decade], decade))


def oldest_of(dated: Iterable[Film]) -> Film:
    # No mesmo ano, o mais conhecido
    return min(dated, key=lambda film: (film.release_year or 0, -film.vote_count, film.tmdb_id))


def breakdown(films: Iterable[Film], movement_rule: MovementRule | None = None) -> Breakdown:
    all_films = list(films)
    # RN-21: distribuições usam só longas
    features = [film for film in all_films if film.is_feature]
    years = [film.release_year for film in features if film.release_year]
    runtimes = [film.runtime for film in features if film.runtime]
    return Breakdown(
        feature_count=len(features),
        short_count=sum(1 for film in all_films if film.is_short),
        median_year=statistics.median(years) if years else None,
        median_runtime=statistics.median(runtimes) if runtimes else None,
        genres=weighted_counts(film.genres for film in features),
        decades=dict(Counter(decade_of(year) for year in years)),
        countries=weighted_counts(film.countries for film in features),
        languages=dict(Counter(film.original_language for film in features if film.original_language)),
        directors={
            person: count
            for person, count in presence_counts(film.directors for film in features).items()
            if count >= 2
        },
        movements=presence_counts(
            movements_of(film, movement_rule) if movement_rule else film.movements for film in all_films
        ),
        awards=presence_counts(film.awards for film in all_films),
        with_wikidata=sum(1 for film in all_films if film.wikidata_id),
    )


def top[Key](counts: dict[Key, float] | dict[Key, int], limit: int) -> list[tuple[Key, float]]:
    return sorted(counts.items(), key=lambda item: (-item[1], str(item[0])))[:limit]
