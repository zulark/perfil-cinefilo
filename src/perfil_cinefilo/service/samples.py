from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.library import Library, RawLibrary
from perfil_cinefilo.enrich.library import build_library
from perfil_cinefilo.enrich.matching import MatchRequest
from perfil_cinefilo.ingest.feed_collector import feed_path
from perfil_cinefilo.ingest.letterboxd_films import film_list_library, read_film_list
from perfil_cinefilo.ingest.letterboxd_rss import feed_film_slugs, parse_rss
from perfil_cinefilo.service.pipeline import AnalysisPipeline, PageProgress
from perfil_cinefilo.settings import Settings

FAILURES_BEFORE_STOPPING = 3


class LetterboxdBlockedError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class SampleDownload:
    username: str
    pages: int
    fetched: int
    error: InputError | None


@dataclass(frozen=True, slots=True)
class SampleFeeds:
    feeds: int
    film_ids: frozenset[int]


@dataclass(frozen=True, slots=True)
class SampleLibraries:
    listed: int
    libraries: tuple[Library, ...]


def download_sample_lists(
    pipeline: AnalysisPipeline, usernames: Sequence[str], on_page: PageProgress | None = None
) -> Iterator[SampleDownload]:
    unavailable_in_a_row = 0
    for username in usernames:
        try:
            download = pipeline.download_list(username, on_page=on_page)
        except InputError as error:
            yield SampleDownload(username, 0, 0, error)
            unavailable = error.code is ErrorCode.LETTERBOXD_UNAVAILABLE
            unavailable_in_a_row = unavailable_in_a_row + 1 if unavailable else 0
            if unavailable_in_a_row >= FAILURES_BEFORE_STOPPING:
                # Várias recusas seguidas indicam bloqueio; insistir só piora
                raise LetterboxdBlockedError from error
            continue
        unavailable_in_a_row = 0
        yield SampleDownload(username, download.pages, download.fetched, None)


def sample_match_requests(pipeline: AnalysisPipeline, usernames: Iterable[str]) -> list[MatchRequest]:
    requests: dict[str, MatchRequest] = {}
    for username in usernames:
        for entry in read_film_list(pipeline.films_directory, username):
            requests.setdefault(entry.slug, MatchRequest(entry.slug, entry.title, entry.year))
    return list(requests.values())


def sample_confirmed_matches(pipeline: AnalysisPipeline) -> dict[str, int]:
    confirmed: dict[str, int] = {}
    for feed in sorted(pipeline.feeds_directory.glob("*.xml")):
        try:
            confirmed.update(feed_film_slugs(feed.read_bytes()))
        except InputError:
            continue
    return confirmed


def sample_feeds(settings: Settings) -> SampleFeeds:
    feeds = sorted((settings.samples_directory / "rss").glob("*.xml"))
    film_ids: set[int] = set()
    for feed in feeds:
        library = saved_feed(settings, feed.stem)
        if library is not None:
            film_ids.update(film.tmdb_id for film in library.watched if film.tmdb_id is not None)
    return SampleFeeds(feeds=len(feeds), film_ids=frozenset(film_ids))


def sample_libraries(settings: Settings, usernames: Iterable[str]) -> SampleLibraries:
    # Só dados locais: listas e feeds salvos, casados com o que já está no catálogo
    directory = settings.samples_directory / "films"
    lists = {name: entries for name in usernames if (entries := read_film_list(directory, name))}
    store = CatalogStore.open(settings.catalog_path)
    try:
        # Uma consulta para todos os perfis: a amostra inteira cabe na memória
        matches = store.film_matches(entry.slug for entries in lists.values() for entry in entries)
        known = {slug: tmdb_id for slug, tmdb_id in matches.items() if tmdb_id is not None}
        raws = [
            film_list_library(name, entries, known, saved_feed(settings, name))
            for name, entries in lists.items()
        ]
        films = store.films(
            {film.tmdb_id for raw in raws for film in raw.watched if film.tmdb_id is not None}
        )
    finally:
        store.close()
    libraries = (build_library(raw, films) for raw in raws)
    minimum = settings.analysis.minimum_distinct_films
    return SampleLibraries(
        listed=len(lists),
        libraries=tuple(library for library in libraries if len(library.films) >= minimum),
    )


def saved_feed(settings: Settings, username: str) -> RawLibrary | None:
    path = feed_path(settings.samples_directory / "rss", username)
    if not path.is_file():
        return None
    try:
        return parse_rss(path.read_bytes(), username)
    except InputError:
        return None
