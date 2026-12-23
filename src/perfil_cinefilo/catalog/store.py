import sqlite3
import threading
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from perfil_cinefilo.catalog.schema import SCHEMA
from perfil_cinefilo.domain.film import (
    CreditRole,
    DatedMovement,
    Film,
    Gender,
    NamedEntity,
    Person,
    WikidataEntity,
)

SQLITE_PARAMETER_CHUNK = 500
# Análises simultâneas gravam no mesmo arquivo, cada uma pela sua conexão
SQLITE_BUSY_SECONDS = 30.0
# A troca para WAL num catálogo novo não respeita o tempo de espera do SQLite: uma abertura por vez
OPENING = threading.Lock()
NAMED_LINKS = (("keyword", "movie_keyword", "keyword_id"), ("company", "movie_company", "company_id"))
WIKIDATA_LINKS = (("movie_movement", "movement_qid"), ("movie_award", "award_qid"))


NOT_FOUND = "not_found"
ADULT = "adult"


@dataclass(frozen=True, slots=True)
class WikidataFacts:
    wikidata_id: str | None
    movements: tuple[WikidataEntity, ...]
    awards: tuple[WikidataEntity, ...]


@dataclass(frozen=True, slots=True)
class DirectorFacts:
    wikidata_id: str | None
    movements: tuple[DatedMovement, ...]


class CatalogStore:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(SCHEMA)

    @classmethod
    def open(cls, path: Path) -> CatalogStore:
        path.parent.mkdir(parents=True, exist_ok=True)
        with OPENING:
            connection = sqlite3.connect(path, timeout=SQLITE_BUSY_SECONDS)
            connection.execute("PRAGMA journal_mode = WAL")
            return cls(connection)

    @classmethod
    def in_memory(cls) -> CatalogStore:
        return cls(sqlite3.connect(":memory:"))

    def close(self) -> None:
        self._connection.close()

    def known_ids(self, movie_ids: Iterable[int], retry_not_found_before: datetime | None = None) -> set[int]:
        # Um 404 antigo deixa de contar como conhecido: o id pode ter voltado ou sido corrigido no TMDB
        wanted = set(movie_ids)
        known = self._ids_in("movie", "id", wanted)
        for chunk in _chunks(wanted):
            for movie_id, reason, updated_at in self._select(
                "SELECT id, reason, updated_at FROM movie_unavailable WHERE id IN ({ids})", chunk
            ):
                expired = (
                    retry_not_found_before is not None
                    and reason == NOT_FOUND
                    and datetime.fromisoformat(updated_at) < retry_not_found_before
                )
                if not expired:
                    known.add(movie_id)
        return known

    def unavailable_ids(self, movie_ids: Iterable[int]) -> set[int]:
        return self._ids_in("movie_unavailable", "id", movie_ids)

    def wikidata_unchecked(self, movie_ids: Iterable[int]) -> set[int]:
        wanted = set(movie_ids)
        return wanted - self._ids_in("movie_wikidata", "movie_id", wanted)

    def save_film(self, film: Film, updated_at: datetime) -> None:
        with self._connection as connection:
            connection.execute("DELETE FROM movie WHERE id = ?", [film.tmdb_id])
            connection.execute("DELETE FROM movie_unavailable WHERE id = ?", [film.tmdb_id])
            connection.execute(
                "INSERT INTO movie (id, original_title, title_portuguese, title_english, original_language, "
                "release_year, runtime, vote_count, vote_average, popularity, poster_path, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    film.tmdb_id,
                    film.original_title,
                    film.title_portuguese,
                    film.title_english,
                    film.original_language,
                    film.release_year,
                    film.runtime,
                    film.vote_count,
                    film.vote_average,
                    film.popularity,
                    film.poster_path,
                    updated_at.isoformat(),
                ],
            )
            connection.executemany(
                "INSERT INTO movie_genre (movie_id, genre_id, position) VALUES (?, ?, ?)",
                [(film.tmdb_id, genre, position) for position, genre in enumerate(film.genres)],
            )
            connection.executemany(
                "INSERT INTO movie_country (movie_id, country_code, position) VALUES (?, ?, ?)",
                [(film.tmdb_id, code, position) for position, code in enumerate(film.countries)],
            )
            for (table, link_table, column), entities in zip(
                NAMED_LINKS, (film.keywords, film.companies), strict=True
            ):
                connection.executemany(
                    f"INSERT INTO {table} (id, name) VALUES (?, ?) "
                    "ON CONFLICT (id) DO UPDATE SET name = excluded.name",
                    [(entity.tmdb_id, entity.name) for entity in entities],
                )
                connection.executemany(
                    f"INSERT INTO {link_table} (movie_id, {column}, position) VALUES (?, ?, ?)",
                    [(film.tmdb_id, entity.tmdb_id, position) for position, entity in enumerate(entities)],
                )
            for role, people in _credits(film).items():
                connection.executemany(
                    "INSERT INTO person (id, name, gender) VALUES (?, ?, ?) "
                    "ON CONFLICT (id) DO UPDATE SET name = excluded.name, gender = excluded.gender",
                    [(person.tmdb_id, person.name, person.gender.value) for person in people],
                )
                connection.executemany(
                    "INSERT INTO movie_person (movie_id, person_id, role, position) VALUES (?, ?, ?, ?)",
                    [
                        (film.tmdb_id, person.tmdb_id, role.value, position)
                        for position, person in enumerate(people)
                    ],
                )

    def mark_unavailable(self, movie_id: int, reason: str, updated_at: datetime) -> None:
        with self._connection as connection:
            connection.execute("DELETE FROM movie WHERE id = ?", [movie_id])
            connection.execute(
                "INSERT INTO movie_unavailable (id, reason, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET reason = excluded.reason, updated_at = excluded.updated_at",
                [movie_id, reason, updated_at.isoformat()],
            )

    def save_wikidata(self, facts: Mapping[int, WikidataFacts], checked_at: datetime) -> None:
        with self._connection as connection:
            for movie_id, movie_facts in facts.items():
                connection.execute(
                    "INSERT INTO movie_wikidata (movie_id, wikidata_id, checked_at) VALUES (?, ?, ?) "
                    "ON CONFLICT (movie_id) DO UPDATE SET wikidata_id = excluded.wikidata_id, "
                    "checked_at = excluded.checked_at",
                    [movie_id, movie_facts.wikidata_id, checked_at.isoformat()],
                )
                for (link_table, column), entities in zip(
                    WIKIDATA_LINKS, (movie_facts.movements, movie_facts.awards), strict=True
                ):
                    connection.execute(f"DELETE FROM {link_table} WHERE movie_id = ?", [movie_id])
                    connection.executemany(
                        "INSERT INTO wikidata_entity (qid, label_portuguese, label_english) VALUES (?, ?, ?) "
                        "ON CONFLICT (qid) DO UPDATE SET label_portuguese = excluded.label_portuguese, "
                        "label_english = excluded.label_english",
                        [(entity.qid, entity.label_portuguese, entity.label_english) for entity in entities],
                    )
                    connection.executemany(
                        f"INSERT OR IGNORE INTO {link_table} (movie_id, {column}) VALUES (?, ?)",
                        [(movie_id, entity.qid) for entity in entities],
                    )

    def director_ids(self, movie_ids: Iterable[int]) -> set[int]:
        found: set[int] = set()
        for chunk in _chunks(movie_ids):
            found.update(
                row[0]
                for row in self._select(
                    "SELECT DISTINCT person_id FROM movie_person "
                    "WHERE role = 'director' AND movie_id IN ({ids})",
                    chunk,
                )
            )
        return found

    def directors_unchecked(self, person_ids: Iterable[int]) -> set[int]:
        wanted = set(person_ids)
        return wanted - self._ids_in("person_wikidata", "person_id", wanted)

    def save_director_facts(self, facts: Mapping[int, DirectorFacts], checked_at: datetime) -> None:
        with self._connection as connection:
            for person_id, person_facts in facts.items():
                connection.execute(
                    "INSERT INTO person_wikidata (person_id, wikidata_id, checked_at) VALUES (?, ?, ?) "
                    "ON CONFLICT (person_id) DO UPDATE SET wikidata_id = excluded.wikidata_id, "
                    "checked_at = excluded.checked_at",
                    [person_id, person_facts.wikidata_id, checked_at.isoformat()],
                )
                connection.execute("DELETE FROM person_movement WHERE person_id = ?", [person_id])
                for movement in person_facts.movements:
                    entity = movement.entity
                    connection.execute(
                        "INSERT INTO wikidata_entity (qid, label_portuguese, label_english) VALUES (?, ?, ?) "
                        "ON CONFLICT (qid) DO UPDATE SET label_portuguese = excluded.label_portuguese, "
                        "label_english = excluded.label_english",
                        [entity.qid, entity.label_portuguese, entity.label_english],
                    )
                    connection.execute(
                        "INSERT INTO movement_period (qid, start_year, end_year) VALUES (?, ?, ?) "
                        "ON CONFLICT (qid) DO UPDATE SET start_year = excluded.start_year, "
                        "end_year = excluded.end_year",
                        [entity.qid, movement.start_year, movement.end_year],
                    )
                    connection.execute(
                        "INSERT OR IGNORE INTO person_movement (person_id, movement_qid) VALUES (?, ?)",
                        [person_id, entity.qid],
                    )
                    connection.execute("DELETE FROM movement_country WHERE qid = ?", [entity.qid])
                    connection.executemany(
                        "INSERT OR IGNORE INTO movement_country (qid, country_code) VALUES (?, ?)",
                        [(entity.qid, country) for country in movement.countries],
                    )

    def film_matches(self, slugs: Iterable[str]) -> dict[str, int | None]:
        # Slug do Letterboxd para id do TMDB; None guarda uma busca que não achou par
        wanted = sorted(set(slugs))
        matches: dict[str, int | None] = {}
        for start in range(0, len(wanted), SQLITE_PARAMETER_CHUNK):
            chunk = wanted[start : start + SQLITE_PARAMETER_CHUNK]
            placeholders = ", ".join("?" * len(chunk))
            for slug, tmdb_id in self._connection.execute(
                f"SELECT slug, tmdb_id FROM letterboxd_film WHERE slug IN ({placeholders})", chunk
            ):
                matches[slug] = tmdb_id
        return matches

    def forget_film_matches(self) -> None:
        # Para refazer o casamento depois de mudar a regra; os pares do RSS voltam na próxima rodada
        with self._connection as connection:
            connection.execute("DELETE FROM letterboxd_film")

    def save_film_match(self, slug: str, tmdb_id: int | None, checked_at: datetime) -> None:
        self.save_film_matches({slug: tmdb_id}, checked_at)

    def save_film_matches(self, matches: Mapping[str, int | None], checked_at: datetime) -> None:
        with self._connection as connection:
            connection.executemany(
                "INSERT OR REPLACE INTO letterboxd_film (slug, tmdb_id, checked_at) VALUES (?, ?, ?)",
                [(slug, tmdb_id, checked_at.isoformat()) for slug, tmdb_id in matches.items()],
            )

    def person_photos(self, person_ids: Iterable[int]) -> dict[int, str | None]:
        # None guarda uma pessoa já consultada que não tem foto; quem falta nunca foi consultado
        photos: dict[int, str | None] = {}
        for chunk in _chunks(person_ids):
            photos.update(
                self._select(
                    "SELECT person_id, photo_path FROM person_photo WHERE person_id IN ({ids})", chunk
                )
            )
        return photos

    def save_person_photo(self, person_id: int, photo_path: str | None, checked_at: datetime) -> None:
        with self._connection as connection:
            connection.execute(
                "INSERT OR REPLACE INTO person_photo (person_id, photo_path, checked_at) VALUES (?, ?, ?)",
                [person_id, photo_path, checked_at.isoformat()],
            )

    def film_count(self) -> int:
        return int(self._connection.execute("SELECT COUNT(*) FROM movie").fetchone()[0])

    def films(self, movie_ids: Iterable[int]) -> dict[int, Film]:
        films: dict[int, Film] = {}
        for chunk in _chunks(movie_ids):
            films.update(self._load_films(chunk))
        return films

    def _select(self, query: str, chunk: Sequence[int]) -> Iterator[tuple[Any, ...]]:
        return self._connection.execute(query.replace("{ids}", _placeholders(chunk)), chunk)

    def _ids_in(self, table: str, column: str, movie_ids: Iterable[int]) -> set[int]:
        found: set[int] = set()
        for chunk in _chunks(movie_ids):
            found.update(
                row[0]
                for row in self._select(f"SELECT {column} FROM {table} WHERE {column} IN ({{ids}})", chunk)
            )
        return found

    def _load_films(self, chunk: Sequence[int]) -> dict[int, Film]:
        genres: defaultdict[int, list[int]] = defaultdict(list)
        for movie_id, genre in self._select(
            "SELECT movie_id, genre_id FROM movie_genre "
            "WHERE movie_id IN ({ids}) ORDER BY movie_id, position",
            chunk,
        ):
            genres[movie_id].append(genre)

        countries: defaultdict[int, list[str]] = defaultdict(list)
        for movie_id, code in self._select(
            "SELECT movie_id, country_code FROM movie_country "
            "WHERE movie_id IN ({ids}) ORDER BY movie_id, position",
            chunk,
        ):
            countries[movie_id].append(code)

        keywords, companies = (self._named_links(chunk, *link) for link in NAMED_LINKS)
        credits = self._credits(chunk)
        wikidata = self._wikidata_facts(chunk)
        director_movements = self._director_movements(chunk)

        films: dict[int, Film] = {}
        for row in self._select(
            "SELECT id, original_title, title_portuguese, title_english, original_language, release_year, "
            "runtime, vote_count, vote_average, popularity, poster_path FROM movie WHERE id IN ({ids})",
            chunk,
        ):
            movie_id = row[0]
            film = Film(
                tmdb_id=movie_id,
                original_title=row[1],
                title_portuguese=row[2],
                title_english=row[3],
                original_language=row[4],
                release_year=row[5],
                runtime=row[6],
                countries=tuple(countries[movie_id]),
                genres=tuple(genres[movie_id]),
                keywords=tuple(keywords[movie_id]),
                companies=tuple(companies[movie_id]),
                directors=tuple(credits[movie_id, CreditRole.DIRECTOR]),
                cinematographers=tuple(credits[movie_id, CreditRole.CINEMATOGRAPHER]),
                composers=tuple(credits[movie_id, CreditRole.COMPOSER]),
                writers=tuple(credits[movie_id, CreditRole.WRITER]),
                cast=tuple(credits[movie_id, CreditRole.CAST]),
                vote_count=row[7],
                vote_average=row[8],
                popularity=row[9],
                poster_path=row[10],
            )
            if (facts := wikidata.get(movie_id)) is not None:
                film = replace(
                    film, wikidata_id=facts.wikidata_id, movements=facts.movements, awards=facts.awards
                )
            if movie_id in director_movements:
                film = replace(film, director_movements=tuple(director_movements[movie_id].values()))
            films[movie_id] = film
        return films

    def _named_links(
        self, chunk: Sequence[int], table: str, link_table: str, column: str
    ) -> defaultdict[int, list[NamedEntity]]:
        linked: defaultdict[int, list[NamedEntity]] = defaultdict(list)
        for movie_id, entity_id, name in self._select(
            f"SELECT {link_table}.movie_id, {table}.id, {table}.name FROM {link_table} "
            f"JOIN {table} ON {table}.id = {link_table}.{column} "
            f"WHERE {link_table}.movie_id IN ({{ids}}) ORDER BY {link_table}.movie_id, {link_table}.position",
            chunk,
        ):
            linked[movie_id].append(NamedEntity(tmdb_id=entity_id, name=name))
        return linked

    def _credits(self, chunk: Sequence[int]) -> defaultdict[tuple[int, CreditRole], list[Person]]:
        credits: defaultdict[tuple[int, CreditRole], list[Person]] = defaultdict(list)
        for movie_id, role, person_id, name, gender in self._select(
            "SELECT movie_person.movie_id, movie_person.role, person.id, person.name, person.gender "
            "FROM movie_person JOIN person ON person.id = movie_person.person_id "
            "WHERE movie_person.movie_id IN ({ids}) "
            "ORDER BY movie_person.movie_id, movie_person.role, movie_person.position",
            chunk,
        ):
            credits[movie_id, CreditRole(role)].append(
                Person(tmdb_id=person_id, name=name, gender=Gender(gender))
            )
        return credits

    def _director_movements(self, chunk: Sequence[int]) -> defaultdict[int, dict[str, DatedMovement]]:
        movements: defaultdict[int, dict[str, DatedMovement]] = defaultdict(dict)
        for movie_id, qid, label_portuguese, label_english, start_year, end_year in self._select(
            "SELECT DISTINCT movie_person.movie_id, wikidata_entity.qid, wikidata_entity.label_portuguese, "
            "wikidata_entity.label_english, movement_period.start_year, movement_period.end_year "
            "FROM movie_person "
            "JOIN person_movement ON person_movement.person_id = movie_person.person_id "
            "JOIN wikidata_entity ON wikidata_entity.qid = person_movement.movement_qid "
            "LEFT JOIN movement_period ON movement_period.qid = wikidata_entity.qid "
            "WHERE movie_person.role = 'director' AND movie_person.movie_id IN ({ids}) "
            "ORDER BY movie_person.movie_id, wikidata_entity.qid",
            chunk,
        ):
            entity = WikidataEntity(qid, label_portuguese, label_english)
            movements[movie_id].setdefault(qid, DatedMovement(entity, start_year, end_year))
        countries: defaultdict[str, list[str]] = defaultdict(list)
        for qid, country in self._connection.execute(
            "SELECT qid, country_code FROM movement_country ORDER BY qid, country_code"
        ):
            countries[qid].append(country)
        return defaultdict(
            dict,
            {
                movie_id: {
                    qid: replace(movement, countries=tuple(countries.get(qid, ())))
                    for qid, movement in by_qid.items()
                }
                for movie_id, by_qid in movements.items()
            },
        )

    def _wikidata_facts(self, chunk: Sequence[int]) -> dict[int, WikidataFacts]:
        identifiers = dict(
            self._select("SELECT movie_id, wikidata_id FROM movie_wikidata WHERE movie_id IN ({ids})", chunk)
        )
        linked: list[defaultdict[int, list[WikidataEntity]]] = []
        for link_table, column in WIKIDATA_LINKS:
            entities: defaultdict[int, list[WikidataEntity]] = defaultdict(list)
            for movie_id, qid, label_portuguese, label_english in self._select(
                f"SELECT {link_table}.movie_id, wikidata_entity.qid, wikidata_entity.label_portuguese, "
                f"wikidata_entity.label_english FROM {link_table} "
                f"JOIN wikidata_entity ON wikidata_entity.qid = {link_table}.{column} "
                f"WHERE {link_table}.movie_id IN ({{ids}}) "
                f"ORDER BY {link_table}.movie_id, wikidata_entity.qid",
                chunk,
            ):
                entities[movie_id].append(WikidataEntity(qid, label_portuguese, label_english))
            linked.append(entities)
        movements, awards = linked
        return {
            movie_id: WikidataFacts(wikidata_id, tuple(movements[movie_id]), tuple(awards[movie_id]))
            for movie_id, wikidata_id in identifiers.items()
        }


def _credits(film: Film) -> dict[CreditRole, tuple[Person, ...]]:
    return {
        CreditRole.DIRECTOR: film.directors,
        CreditRole.CINEMATOGRAPHER: film.cinematographers,
        CreditRole.COMPOSER: film.composers,
        CreditRole.WRITER: film.writers,
        CreditRole.CAST: film.cast,
    }


def _chunks(movie_ids: Iterable[int]) -> Iterator[Sequence[int]]:
    values = sorted(set(movie_ids))
    for start in range(0, len(values), SQLITE_PARAMETER_CHUNK):
        yield values[start : start + SQLITE_PARAMETER_CHUNK]


def _placeholders(values: Sequence[int]) -> str:
    return ", ".join("?" for _ in values)
