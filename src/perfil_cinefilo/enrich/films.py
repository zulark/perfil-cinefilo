import asyncio
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from perfil_cinefilo.catalog.store import ADULT, NOT_FOUND, CatalogStore
from perfil_cinefilo.catalog.tmdb_payload import film_from_payload
from perfil_cinefilo.catalog.wikidata import WikidataClient, batches
from perfil_cinefilo.domain.errors import InputError
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.tmdb.client import TmdbAuthenticationError, TmdbClient

Clock = Callable[[], datetime]
Progress = Callable[[int, int], None]


@dataclass(frozen=True, slots=True)
class FilmLoadReport:
    films: dict[int, Film]
    unavailable: frozenset[int]
    failed: frozenset[int]
    fetched_from_tmdb: int
    wikidata_checked: int
    wikidata_failed: bool


async def load_films(
    movie_ids: Iterable[int],
    store: CatalogStore,
    tmdb: TmdbClient,
    wikidata: WikidataClient | None,
    concurrency: int,
    wikidata_batch_size: int,
    clock: Clock = lambda: datetime.now(UTC),
    retry_not_found_after: timedelta | None = None,
    on_progress: Progress | None = None,
) -> FilmLoadReport:
    wanted = sorted(set(movie_ids))
    cutoff = clock() - retry_not_found_after if retry_not_found_after is not None else None
    missing = sorted(set(wanted) - store.known_ids(wanted, retry_not_found_before=cutoff))
    failed = await _fetch_missing(missing, store, tmdb, concurrency, clock, on_progress)

    available = store.known_ids(wanted) - store.unavailable_ids(wanted)
    wikidata_checked = 0
    wikidata_failed = False
    if wikidata is not None:
        for batch in batches(store.wikidata_unchecked(available), wikidata_batch_size):
            try:
                facts = await wikidata.facts_for(batch)
            except InputError:
                # Movimentos e prêmios são opcionais; o perfil segue sem eles
                wikidata_failed = True
                break
            store.save_wikidata(facts, clock())
            wikidata_checked += len(batch)
        directors = store.directors_unchecked(store.director_ids(available))
        for batch in [] if wikidata_failed else batches(directors, wikidata_batch_size):
            try:
                director_facts = await wikidata.director_facts(batch)
            except InputError:
                wikidata_failed = True
                break
            store.save_director_facts(director_facts, clock())

    return FilmLoadReport(
        films=store.films(wanted),
        unavailable=frozenset(store.unavailable_ids(wanted)),
        failed=frozenset(failed),
        fetched_from_tmdb=len(missing) - len(failed),
        wikidata_checked=wikidata_checked,
        wikidata_failed=wikidata_failed,
    )


async def _fetch_missing(
    missing: list[int],
    store: CatalogStore,
    tmdb: TmdbClient,
    concurrency: int,
    clock: Clock,
    on_progress: Progress | None,
) -> set[int]:
    semaphore = asyncio.Semaphore(concurrency)
    failed: set[int] = set()
    done = 0

    async def fetch(movie_id: int) -> None:
        nonlocal done
        await save(movie_id)
        done += 1
        if on_progress is not None:
            on_progress(done, len(missing))

    async def save(movie_id: int) -> None:
        async with semaphore:
            try:
                payload = await tmdb.movie_details(movie_id)
            except InputError:
                failed.add(movie_id)
                return
        if payload is None:
            store.mark_unavailable(movie_id, NOT_FOUND, clock())
            return
        film = film_from_payload(payload)
        if film is None:
            store.mark_unavailable(movie_id, ADULT, clock())
        else:
            try:
                store.save_film(film, clock())
            except sqlite3.IntegrityError:
                # Dado inesperado em um filme não pode derrubar a rodada; ele fica para a próxima
                failed.add(movie_id)

    try:
        async with asyncio.TaskGroup() as group:
            for movie_id in missing:
                group.create_task(fetch(movie_id))
    except* TmdbAuthenticationError as errors:
        # Token recusado é um erro só, não um por filme
        raise errors.exceptions[0] from None
    return failed
