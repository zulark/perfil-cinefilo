# Refaz o perfil de exemplo do site e o contrato dos testes: gosto inventado, filmes reais do catálogo.
# Uso: uv run python scripts/build_example.py
import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from perfil_cinefilo.analysis.engine import build_profile
from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.enrich.library import build_library
from perfil_cinefilo.ingest.letterboxd_films import FilmListEntry, film_list_library
from perfil_cinefilo.service.photos import people_shown
from perfil_cinefilo.service.pipeline import Analysis, AnalysisPipeline, load_population
from perfil_cinefilo.service.rendering import render_profile
from perfil_cinefilo.settings import load_settings

USERNAMES = {Locale.PORTUGUESE: "exemplo", Locale.ENGLISH: "example"}
DEMO_DIRECTORY = Path("web/demo")
CONTRACT_PATH = Path("tests/fixtures/profile_example.json")
FAVORITE_DIRECTORS = (
    ("Wong Kar-wai", 10),
    ("John Carpenter", 8),
    ("David Cronenberg", 7),
    ("Dario Argento", 6),
    ("David Lynch", 5),
    ("Claire Denis", 4),
)
FAVORITE_COUNTRIES = (("JP", 18), ("FR", 18), ("IT", 14), ("BR", 10), ("KR", 6), ("HK", 6))
# Média do catálogo → nota da pessoa inventada
STARS = ((8.0, 5.0), (7.6, 4.5), (7.1, 4.0), (6.6, 3.5), (0.0, 3.0))
HORROR, ROMANCE = 27, 10749
FILMS_BY_GENRE = """
    SELECT movie.id, movie.vote_average FROM movie JOIN movie_genre ON movie_genre.movie_id = movie.id
    WHERE movie_genre.genre_id = ? AND movie.vote_average >= ? AND movie.release_year BETWEEN ? AND ?
      AND NOT EXISTS (
        SELECT 1 FROM movie_genre other
        WHERE other.movie_id = movie.id AND other.genre_id IN (16, 28, 878, 10751)
      )
    ORDER BY movie.vote_count DESC LIMIT ?
"""
FILMS_BY_DIRECTOR = """
    SELECT movie.id, movie.vote_average FROM movie
    JOIN movie_person ON movie_person.movie_id = movie.id AND movie_person.role = 'director'
    JOIN person ON person.id = movie_person.person_id
    WHERE person.name = ? AND movie.runtime >= 60
    ORDER BY movie.vote_count DESC LIMIT ?
"""
FILMS_BY_COUNTRY = """
    SELECT movie.id, movie.vote_average FROM movie JOIN movie_country ON movie_country.movie_id = movie.id
    WHERE movie_country.country_code = ? AND movie.vote_average >= 7
      AND NOT EXISTS (
        SELECT 1 FROM movie_genre other WHERE other.movie_id = movie.id AND other.genre_id = 16
      )
    ORDER BY movie.vote_count DESC LIMIT ?
"""


def main() -> None:
    settings = load_settings()
    # Uma conexão só de leitura para as buscas por gosto, que o resto do projeto não precisa
    connection = sqlite3.connect(f"file:{settings.catalog_path.as_posix()}?mode=ro", uri=True)
    ratings = {
        **_picked(connection, FILMS_BY_COUNTRY, FAVORITE_COUNTRIES),
        **_picked(connection, FILMS_BY_GENRE, [(ROMANCE, 7.0, 1940, 2016, 95)]),
        **_picked(
            connection, FILMS_BY_GENRE, [(HORROR, 6.3, 1920, 1969, 25), (HORROR, 6.3, 1970, 1996, 110)]
        ),
        **_picked(connection, FILMS_BY_GENRE, [(HORROR, 6.8, 1997, 2019, 25)]),
        **_picked(connection, FILMS_BY_DIRECTOR, FAVORITE_DIRECTORS, bonus=0.5),
    }
    connection.close()

    store = CatalogStore.open(settings.catalog_path)
    films = store.films(ratings)
    store.close()
    entries = [
        FilmListEntry(
            f"example-{movie_id}", film.original_title, film.release_year, ratings[movie_id], liked=False
        )
        for movie_id, film in films.items()
    ]
    raw = film_list_library(
        USERNAMES[Locale.PORTUGUESE], entries, {f"example-{movie_id}": movie_id for movie_id in films}
    )
    profile = build_profile(build_library(raw, films), settings.analysis, load_population(settings))
    with AnalysisPipeline(settings) as pipeline:
        photos = pipeline.photos(people_shown(profile.portrait))
    analysis = Analysis(profile, photos, reference_failed=False)

    DEMO_DIRECTORY.mkdir(parents=True, exist_ok=True)
    for locale, username in USERNAMES.items():
        rendered = {
            **render_profile(analysis, locale, settings.unmatched_warning_share),
            "username": username,
        }
        content = json.dumps(rendered, ensure_ascii=False, indent=2) + "\n"
        (DEMO_DIRECTORY / f"{locale.value}.json").write_text(content, encoding="utf-8", newline="\n")
        if locale is Locale.PORTUGUESE:
            CONTRACT_PATH.write_text(content, encoding="utf-8", newline="\n")


def _picked(
    connection: sqlite3.Connection, query: str, choices: Iterable[tuple[str | float, ...]], bonus: float = 0
) -> dict[int, float]:
    return {
        movie_id: min(5.0, next(stars for floor, stars in STARS if (average or 0) >= floor) + bonus)
        for parameters in choices
        for movie_id, average in connection.execute(query, parameters)
    }


if __name__ == "__main__":
    main()
