import statistics
from collections import defaultdict
from collections.abc import Iterator, Sequence

from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.analysis.detectors.base import Detector, breadth, loved_first
from perfil_cinefilo.analysis.people import Presence
from perfil_cinefilo.domain.film import Film, Gender, Person
from perfil_cinefilo.domain.finding import Finding, Theme


def _rated_by_director(context: AnalysisContext) -> dict[Person, list[tuple[Film, float]]]:
    by_director: defaultdict[Person, list[tuple[Film, float]]] = defaultdict(list)
    for film, rating in context.library.rated_features():
        for person in dict.fromkeys(film.directors):
            by_director[person].append((film, rating))
    return dict(by_director)


def director_never_disappoints(context: AnalysisContext) -> Iterator[Finding]:
    name = "director_never_disappoints"
    minimum_films, minimum_rating = (
        context.value(name, "minimum_films"),
        context.value(name, "minimum_rating"),
    )
    for person, rated in sorted(_rated_by_director(context).items(), key=lambda item: item[0].tmdb_id):
        ratings = [rating for _, rating in rated]
        if len(rated) >= minimum_films and min(ratings) >= minimum_rating:
            yield Finding(
                detector=name,
                theme=Theme.AUTHORS,
                magnitude=len(rated),
                sample_size=len(rated),
                slots={"director": person, "count": len(rated), "lowest": min(ratings)},
                evidence=tuple(film.tmdb_id for film, _ in rated),
                cites_concrete=True,
            )


def director_grudge(context: AnalysisContext) -> Iterator[Finding]:
    name = "director_grudge"
    minimum_films, maximum_average = (
        context.value(name, "minimum_films"),
        context.value(name, "maximum_average"),
    )
    for person, rated in sorted(_rated_by_director(context).items(), key=lambda item: item[0].tmdb_id):
        average = statistics.fmean(rating for _, rating in rated)
        if len(rated) >= minimum_films and average <= maximum_average:
            yield Finding(
                detector=name,
                theme=Theme.AUTHORS,
                magnitude=len(rated) * (3 - average),
                sample_size=len(rated),
                slots={"director": person, "count": len(rated), "average": average},
                evidence=tuple(film.tmdb_id for film, _ in rated),
                cites_concrete=True,
            )


def women_directors(context: AnalysisContext) -> Iterator[Finding]:
    name = "women_directors"
    features = [film for film in context.features if film.directors]
    if len(features) < context.value(name, "minimum_films"):
        return
    directed = [film for film in features if any(person.gender is Gender.FEMALE for person in film.directors)]
    share = len(directed) / len(features)
    if share >= context.value(name, "minimum_share"):
        yield Finding(
            detector=name,
            theme=Theme.AUTHORS,
            magnitude=share,
            sample_size=len(features),
            slots={"share": share, "count": len(directed), "total": len(features)},
            evidence=tuple(film.tmdb_id for film in directed),
        )


def _is_frequent(context: AnalysisContext, name: str, film_count: int) -> bool:
    return film_count >= context.value(name, "minimum_films") and breadth(
        film_count, len(context.features)
    ) >= context.value(name, "minimum_breadth")


def actor_devotion(context: AnalysisContext) -> Iterator[Finding]:
    name = "actor_devotion"
    if not context.cast:
        return
    presence = context.cast[0]
    if _is_frequent(context, name, presence.film_count):
        yield Finding(
            detector=name,
            theme=Theme.AUTHORS,
            magnitude=breadth(presence.film_count, len(context.features)),
            sample_size=presence.film_count,
            slots={
                "person": presence.person,
                "count": presence.film_count,
                "film": context.affection.favorite(presence.films),
            },
            evidence=loved_first(context, presence.films),
            cites_concrete=True,
        )


def director_actor_duo(context: AnalysisContext) -> Iterator[Finding]:
    name = "director_actor_duo"
    together: defaultdict[tuple[int, int], list[Film]] = defaultdict(list)
    people: dict[int, Person] = {}
    for presence in context.cast:
        if presence.film_count < context.value(name, "minimum_films"):
            break
        for film in presence.films:
            for director in dict.fromkeys(film.directors):
                if director.tmdb_id != presence.person.tmdb_id:
                    together[director.tmdb_id, presence.person.tmdb_id].append(film)
                    people |= {director.tmdb_id: director, presence.person.tmdb_id: presence.person}
    if not together:
        return
    pair = min(together, key=lambda item: (-len(together[item]), item))
    films = together[pair]
    if _is_frequent(context, name, len(films)):
        yield Finding(
            detector=name,
            theme=Theme.AUTHORS,
            magnitude=breadth(len(films), len(context.features)),
            sample_size=len(films),
            slots={
                "director": people[pair[0]],
                "actor": people[pair[1]],
                "count": len(films),
                "film": context.affection.favorite(films),
            },
            evidence=loved_first(context, films),
            cites_concrete=True,
        )


def cinematographer_thread(context: AnalysisContext) -> Iterator[Finding]:
    yield from _thread(context, "cinematographer_thread", context.cinematographers)


def composer_thread(context: AnalysisContext) -> Iterator[Finding]:
    defaults = context.config.signals.default_composers
    chosen = [presence for presence in context.composers if presence.person.tmdb_id not in defaults]
    yield from _thread(context, "composer_thread", chosen)


def _thread(context: AnalysisContext, name: str, presences: Sequence[Presence]) -> Iterator[Finding]:
    # Só é um fio quando liga filmes de vários diretores: parceria fixa já aparece no diretor
    for presence in presences:
        if not _is_frequent(context, name, presence.film_count):
            return
        directors = {
            director.tmdb_id
            for film in presence.films
            for director in film.directors
            if director.tmdb_id != presence.person.tmdb_id
        }
        if len(directors) < context.value(name, "minimum_directors"):
            continue
        yield Finding(
            detector=name,
            theme=Theme.B_SIDE,
            magnitude=breadth(presence.film_count, len(context.features)),
            sample_size=presence.film_count,
            slots={
                "person": presence.person,
                "count": presence.film_count,
                "directors": len(directors),
                "film": context.affection.favorite(presence.films),
            },
            evidence=loved_first(context, presence.films),
            cites_concrete=True,
        )
        return


DETECTORS: tuple[Detector, ...] = (
    Detector("director_never_disappoints", Theme.AUTHORS, director_never_disappoints),
    Detector("director_grudge", Theme.AUTHORS, director_grudge),
    Detector("women_directors", Theme.AUTHORS, women_directors),
    Detector("actor_devotion", Theme.AUTHORS, actor_devotion),
    Detector("director_actor_duo", Theme.AUTHORS, director_actor_duo),
    Detector("cinematographer_thread", Theme.B_SIDE, cinematographer_thread),
    Detector("composer_thread", Theme.B_SIDE, composer_thread),
)
