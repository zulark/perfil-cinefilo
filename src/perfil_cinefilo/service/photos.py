import asyncio
import sqlite3
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.domain.errors import InputError
from perfil_cinefilo.domain.portrait import Portrait
from perfil_cinefilo.tmdb.client import TmdbAuthenticationError, TmdbClient

Clock = Callable[[], datetime]


def people_shown(portrait: Portrait) -> set[int]:
    credits = portrait.credits
    main_crew = (credits.director, credits.writer, credits.cinematographer, credits.composer)
    shown = [*portrait.directors, *credits.cast, *(presence for presence in main_crew if presence)]
    return {presence.person.tmdb_id for presence in shown}


async def load_photos(
    person_ids: Iterable[int],
    store: CatalogStore,
    tmdb: TmdbClient,
    concurrency: int,
    timeout_seconds: float,
    clock: Clock = lambda: datetime.now(UTC),
) -> dict[int, str | None]:
    # Foto é enfeite: quem falhar ou demorar fica sem, e volta a ser procurado na próxima análise
    wanted = set(person_ids)
    photos = store.person_photos(wanted)
    semaphore = asyncio.Semaphore(concurrency)

    async def fetch(person_id: int) -> None:
        async with semaphore:
            try:
                payload = await tmdb.person_details(person_id)
                photo_path = str((payload or {}).get("profile_path") or "") or None
                store.save_person_photo(person_id, photo_path, clock())
            except InputError, TmdbAuthenticationError, sqlite3.Error, ValueError:
                return
        photos[person_id] = photo_path

    try:
        async with asyncio.timeout(timeout_seconds):
            await asyncio.gather(*(fetch(person_id) for person_id in sorted(wanted - photos.keys())))
    except TimeoutError:
        pass
    return photos
