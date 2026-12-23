import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from perfil_cinefilo.catalog.store import CatalogStore, WikidataFacts
from perfil_cinefilo.catalog.tmdb_payload import film_from_payload
from perfil_cinefilo.domain.film import Film, WikidataEntity
from support.tmdb_payloads import movie_payload

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def stalker(**overrides: Any) -> Film:
    film = film_from_payload(movie_payload(**overrides))
    assert film is not None
    return film


def test_saved_film_comes_back_identical():
    store = CatalogStore.in_memory()
    film = stalker()

    store.save_film(film, NOW)

    assert store.films([1398]) == {1398: film}


def test_saving_again_replaces_genres_and_credits():
    store = CatalogStore.in_memory()
    store.save_film(stalker(), NOW)

    store.save_film(stalker(genres=[{"id": 18, "name": "Drama"}], credits={"cast": [], "crew": []}), NOW)

    film = store.films([1398])[1398]
    assert film.genres == (18,)
    assert film.directors == ()


def test_known_ids_include_unavailable_films():
    store = CatalogStore.in_memory()
    store.save_film(stalker(), NOW)
    store.mark_unavailable(999, "not_found", NOW)

    assert store.known_ids([1398, 999, 5]) == {1398, 999}
    assert store.unavailable_ids([1398, 999]) == {999}
    assert store.films([999]) == {}


def test_wikidata_facts_are_attached_to_films():
    store = CatalogStore.in_memory()
    store.save_film(stalker(), NOW)
    palme = WikidataEntity("Q179808", "Palma de Ouro", "Palme d'Or")

    store.save_wikidata({1398: WikidataFacts("Q200437", (), (palme,))}, NOW)

    film = store.films([1398])[1398]
    assert film.wikidata_id == "Q200437"
    assert film.awards == (palme,)
    assert store.wikidata_unchecked([1398, 655]) == {655}


def test_film_checked_without_wikidata_match_is_not_checked_again():
    store = CatalogStore.in_memory()
    store.save_film(stalker(), NOW)

    store.save_wikidata({1398: WikidataFacts(None, (), ())}, NOW)

    assert store.wikidata_unchecked([1398]) == set()
    assert store.films([1398])[1398].wikidata_id is None


def test_store_reads_many_ids_in_chunks():
    store = CatalogStore.in_memory()
    for movie_id in range(1, 1_201):
        store.save_film(stalker(movie_id=movie_id), NOW)

    assert len(store.films(range(1, 1_201))) == 1_200


def test_old_not_found_entries_are_tried_again_but_adult_films_are_not():
    store = CatalogStore.in_memory()
    store.mark_unavailable(1, "not_found", datetime(2026, 1, 1, tzinfo=UTC))
    store.mark_unavailable(2, "not_found", NOW)
    store.mark_unavailable(3, "adult", datetime(2026, 1, 1, tzinfo=UTC))

    assert store.known_ids([1, 2, 3]) == {1, 2, 3}
    assert store.known_ids([1, 2, 3], retry_not_found_before=datetime(2026, 11, 10, tzinfo=UTC)) == {2, 3}


def test_person_in_two_roles_is_saved_once_per_role():
    person = {"id": 100, "name": "Pessoa Completa", "gender": 1}
    credits = {
        "cast": [{**person, "order": 0}],
        "crew": [{**person, "job": "Director"}, {**person, "job": "Screenplay"}, {**person, "job": "Writer"}],
    }
    store = CatalogStore.in_memory()
    film = stalker(credits=credits)

    store.save_film(film, NOW)

    assert store.films([1398])[1398] == film


def test_director_movements_reach_the_films_they_directed():
    from perfil_cinefilo.catalog.store import DirectorFacts
    from perfil_cinefilo.domain.film import DatedMovement

    store = CatalogStore.in_memory()
    store.save_film(stalker(), NOW)
    movement = DatedMovement(WikidataEntity("Q1", "Cinema Poético", "Poetic Cinema"), 1960, 1985)

    assert store.director_ids([1398]) == {100}
    store.save_director_facts({100: DirectorFacts("Q2", (movement,)), 101: DirectorFacts(None, ())}, NOW)

    assert store.films([1398])[1398].director_movements == (movement,)
    assert store.directors_unchecked([100, 101, 102]) == {102}


def test_film_matches_round_trip_and_can_be_forgotten():
    from datetime import UTC, datetime

    store = CatalogStore.in_memory()
    store.save_film_matches({"stalker": 1398, "nada": None}, datetime(2026, 12, 10, tzinfo=UTC))

    assert store.film_matches(["stalker", "nada", "outro"]) == {"stalker": 1398, "nada": None}
    store.forget_film_matches()
    assert store.film_matches(["stalker"]) == {}


def test_person_photos_tell_a_person_without_photo_from_one_never_checked():
    store = CatalogStore.in_memory()

    store.save_person_photo(100, "/rosto.jpg", NOW)
    store.save_person_photo(101, None, NOW)

    assert store.person_photos([100, 101, 102]) == {100: "/rosto.jpg", 101: None}


def test_an_existing_catalog_gains_the_photo_table_and_keeps_its_films(tmp_path: Path):
    path = tmp_path / "catalog.sqlite"
    store = CatalogStore.open(path)
    store.save_film(stalker(), NOW)
    store.close()
    # Catálogo de antes desta tabela existir
    connection = sqlite3.connect(path)
    connection.execute("DROP TABLE person_photo")
    connection.close()

    reopened = CatalogStore.open(path)
    try:
        assert reopened.person_photos([100]) == {}
        assert reopened.film_count() == 1
    finally:
        reopened.close()


def test_a_new_catalog_can_be_opened_by_many_threads_at_once(tmp_path: Path) -> None:
    def open_together(path: Path) -> None:
        ready.wait()
        CatalogStore.open(path).close()

    for attempt in range(20):
        ready = threading.Barrier(8)
        with ThreadPoolExecutor(8) as threads:
            list(threads.map(open_together, [tmp_path / f"catalog-{attempt}.sqlite"] * 8))
