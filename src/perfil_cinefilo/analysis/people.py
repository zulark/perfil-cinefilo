import statistics
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from perfil_cinefilo.analysis.config import PeopleSettings
from perfil_cinefilo.domain.film import CreditRole, Film, Person


@dataclass(frozen=True, slots=True)
class Presence:
    person: Person
    films: tuple[Film, ...]
    average: float | None

    @property
    def film_count(self) -> int:
        return len(self.films)

    def sort_key(self) -> tuple[int, float, int]:
        # Empate: quem a pessoa avalia melhor; sem notas, a ordem do id
        return (-len(self.films), -(self.average or 0.0), self.person.tmdb_id)


def people_in(film: Film, role: CreditRole) -> tuple[Person, ...]:
    match role:
        case CreditRole.DIRECTOR:
            return film.directors
        case CreditRole.CINEMATOGRAPHER:
            return film.cinematographers
        case CreditRole.COMPOSER:
            return film.composers
        case CreditRole.WRITER:
            return film.writers
        case CreditRole.CAST:
            return film.cast


def rank_presences(
    films: Iterable[Film], role: CreditRole, ratings: Mapping[int, float]
) -> tuple[Presence, ...]:
    by_person: defaultdict[int, list[Film]] = defaultdict(list)
    people: dict[int, Person] = {}
    for film in films:
        for person in {person.tmdb_id: person for person in people_in(film, role)}.values():
            people.setdefault(person.tmdb_id, person)
            by_person[person.tmdb_id].append(film)
    presences = [
        Presence(people[identifier], tuple(filmography), _average(filmography, ratings))
        for identifier, filmography in by_person.items()
    ]
    return tuple(sorted(presences, key=Presence.sort_key))


def rank_cast(
    films: Sequence[Film], ratings: Mapping[int, float], settings: PeopleSettings
) -> tuple[Presence, ...]:
    on_screen = [film for film in films if not settings.cast_excluded_genres & set(film.genres)]
    return rank_presences(on_screen, CreditRole.CAST, ratings)


def leading_presence(
    presences: Sequence[Presence], already_named: Collection[int], settings: PeopleSettings
) -> Presence | None:
    # Quem escreve o que dirige apareceria duas vezes na ficha: entra outro nome, se houver um à altura
    frequent = [presence for presence in presences if presence.film_count >= settings.minimum_films]
    if not frequent:
        return None
    enough = frequent[0].film_count * settings.alternative_ratio
    return next(
        (
            presence
            for presence in frequent
            if presence.person.tmdb_id not in already_named and presence.film_count >= enough
        ),
        frequent[0],
    )


def _average(films: Iterable[Film], ratings: Mapping[int, float]) -> float | None:
    rated = [ratings[film.tmdb_id] for film in films if film.tmdb_id in ratings]
    return statistics.fmean(rated) if rated else None
