from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from perfil_cinefilo.domain.film import Film


class Mode(StrEnum):
    QUICK = "quick"
    COMPLETE = "complete"


@dataclass(frozen=True, slots=True)
class FilmReference:
    title: str
    year: int | None
    letterboxd_uri: str | None = None
    tmdb_id: int | None = None

    def sort_key(self) -> tuple[str, int, str, int]:
        return (self.title.casefold(), self.year or 0, self.letterboxd_uri or "", self.tmdb_id or 0)


@dataclass(frozen=True, slots=True)
class RawRating:
    film: FilmReference
    rating: float


@dataclass(frozen=True, slots=True)
class RawViewing:
    film: FilmReference
    watched_on: date | None
    rating: float | None
    rewatch: bool

    def sort_key(self) -> tuple[date, tuple[str, int, str, int], float, bool]:
        return (self.watched_on or date.min, self.film.sort_key(), self.rating or 0.0, self.rewatch)


@dataclass(frozen=True, slots=True)
class RawReview:
    film: FilmReference
    watched_on: date | None
    text_length: int

    def sort_key(self) -> tuple[date, tuple[str, int, str, int], int]:
        return (self.watched_on or date.min, self.film.sort_key(), self.text_length)


@dataclass(frozen=True, slots=True)
class RawLibrary:
    mode: Mode
    username: str | None
    watched: tuple[FilmReference, ...]
    ratings: tuple[RawRating, ...]
    viewings: tuple[RawViewing, ...]
    reviews: tuple[RawReview, ...]
    watchlist: tuple[FilmReference, ...]
    liked: tuple[FilmReference, ...]
    favorites: tuple[FilmReference, ...]
    unresolved_favorites: int


def is_valid_rating(value: float) -> bool:
    return 0.5 <= value <= 5.0 and (value * 2).is_integer()


@dataclass(frozen=True, slots=True)
class Viewing:
    film_id: int
    watched_on: date | None
    rating: float | None
    rewatch: bool


@dataclass(frozen=True, slots=True)
class Library:
    # Biblioteca já casada com o catálogo: só filmes reconhecidos, um registro por filme distinto (RN-20)
    mode: Mode
    username: str | None
    films: Mapping[int, Film]
    ratings: Mapping[int, float]
    liked: frozenset[int]
    viewings: tuple[Viewing, ...]
    unmatched_count: int

    def feature_films(self) -> list[Film]:
        return [film for _, film in sorted(self.films.items()) if film.is_feature]

    def reference_year(self) -> int | None:
        # RN-58b: o ano do registro mais recente, senão o maior ano de lançamento; nunca a data de hoje
        dates = [viewing.watched_on for viewing in self.viewings if viewing.watched_on is not None]
        if dates:
            return max(dates).year
        years = [film.release_year for film in self.films.values() if film.release_year is not None]
        return max(years, default=None)

    def rated_features(self) -> list[tuple[Film, float]]:
        return [
            (film, self.ratings[film.tmdb_id])
            for film in self.feature_films()
            if film.tmdb_id in self.ratings
        ]
