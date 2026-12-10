from dataclasses import dataclass
from enum import StrEnum

from perfil_cinefilo.domain.locale import Locale

FEATURE_MINIMUM_MINUTES = 40
TV_MOVIE_GENRE = 10770


class Gender(StrEnum):
    FEMALE = "female"
    MALE = "male"
    NON_BINARY = "non_binary"
    UNKNOWN = "unknown"


class CreditRole(StrEnum):
    DIRECTOR = "director"
    CINEMATOGRAPHER = "cinematographer"
    COMPOSER = "composer"
    WRITER = "writer"
    CAST = "cast"


@dataclass(frozen=True, slots=True)
class Person:
    tmdb_id: int
    name: str
    gender: Gender


@dataclass(frozen=True, slots=True)
class NamedEntity:
    tmdb_id: int
    name: str


@dataclass(frozen=True, slots=True)
class WikidataEntity:
    qid: str
    label_portuguese: str | None
    label_english: str | None

    def label(self, locale: Locale) -> str:
        preferred = self.label_portuguese if locale is Locale.PORTUGUESE else self.label_english
        return preferred or self.label_english or self.label_portuguese or self.qid


@dataclass(frozen=True, slots=True)
class DatedMovement:
    # Movimento de um diretor, com o período em que o Wikidata o situa (anos podem faltar)
    entity: WikidataEntity
    start_year: int | None
    end_year: int | None
    countries: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Film:
    tmdb_id: int
    original_title: str
    title_portuguese: str | None
    title_english: str | None
    original_language: str | None
    release_year: int | None
    runtime: int | None
    countries: tuple[str, ...]
    genres: tuple[int, ...]
    keywords: tuple[NamedEntity, ...]
    companies: tuple[NamedEntity, ...]
    directors: tuple[Person, ...]
    cinematographers: tuple[Person, ...]
    composers: tuple[Person, ...]
    writers: tuple[Person, ...]
    cast: tuple[Person, ...]
    vote_count: int
    vote_average: float | None
    popularity: float | None
    poster_path: str | None
    wikidata_id: str | None = None
    movements: tuple[WikidataEntity, ...] = ()
    awards: tuple[WikidataEntity, ...] = ()
    director_movements: tuple[DatedMovement, ...] = ()

    @property
    def is_feature(self) -> bool:
        # Glossário: longa = ≥ 40 min e não é Filme para TV; duração desconhecida conta como longa
        if TV_MOVIE_GENRE in self.genres:
            return False
        return not self.runtime or self.runtime >= FEATURE_MINIMUM_MINUTES

    @property
    def is_short(self) -> bool:
        return bool(self.runtime) and not self.is_feature and TV_MOVIE_GENRE not in self.genres

    def title(self, locale: Locale) -> str:
        # RN-65: título no idioma da interface, senão o original
        localized = self.title_portuguese if locale is Locale.PORTUGUESE else self.title_english
        return localized or self.original_title
