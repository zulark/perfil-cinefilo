from collections.abc import Mapping

from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.library import Library, RawLibrary, Viewing


def build_library(raw: RawLibrary, films: Mapping[int, Film]) -> Library:
    # Junta a biblioteca crua ao catálogo; filmes sem par contam só como não reconhecidos (RN-14)
    watched_ids = {film.tmdb_id for film in raw.watched if film.tmdb_id is not None}
    known = {movie_id: films[movie_id] for movie_id in sorted(watched_ids) if movie_id in films}
    unmatched = sum(1 for film in raw.watched if film.tmdb_id is None or film.tmdb_id not in films)
    ratings = {
        rating.film.tmdb_id: rating.rating
        for rating in raw.ratings
        if rating.film.tmdb_id is not None and rating.film.tmdb_id in known
    }
    liked = frozenset(
        film.tmdb_id for film in raw.liked if film.tmdb_id is not None and film.tmdb_id in known
    )
    viewings = tuple(
        Viewing(viewing.film.tmdb_id, viewing.watched_on, viewing.rating, viewing.rewatch)
        for viewing in raw.viewings
        if viewing.film.tmdb_id is not None and viewing.film.tmdb_id in known
    )
    return Library(
        mode=raw.mode,
        username=raw.username,
        films=known,
        ratings=ratings,
        liked=liked,
        viewings=viewings,
        unmatched_count=unmatched,
    )
