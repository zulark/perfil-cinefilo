import asyncio
import json
import logging
import shutil
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Self

import httpx

from perfil_cinefilo import __version__
from perfil_cinefilo.analysis.engine import Profile, build_profile
from perfil_cinefilo.analysis.population import Population, population_from_mapping
from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.catalog.wikidata import WikidataClient
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.library import Library, RawLibrary
from perfil_cinefilo.enrich.films import FilmLoadReport, load_films
from perfil_cinefilo.enrich.library import build_library
from perfil_cinefilo.enrich.matching import MatchReport, MatchRequest, match_films
from perfil_cinefilo.ingest.feed_collector import feed_path
from perfil_cinefilo.ingest.letterboxd_films import (
    FilmListDownload,
    Throttle,
    download_film_list,
    film_list_library,
    forget_film_list,
    read_film_list,
)
from perfil_cinefilo.ingest.letterboxd_rss import USERNAME_PATTERN, feed_film_slugs, fetch_rss, parse_rss
from perfil_cinefilo.service.letterboxd_queue import LetterboxdQueue
from perfil_cinefilo.service.photos import load_photos, people_shown
from perfil_cinefilo.settings import Settings
from perfil_cinefilo.tmdb.client import TmdbAuthenticationError, TmdbClient
from perfil_cinefilo.tmdb.rate_limiter import RateLimiter

USER_AGENT = f"perfil-cinefilo/{__version__} (projeto pessoal)"
logger = logging.getLogger(__name__)


class Stage(StrEnum):
    FILMS = "films"
    MATCHING = "matching"
    DETAILS = "details"
    READING = "reading"


# Etapa, quanto já foi e o total; o total é None quando ainda não se sabe (páginas da lista)
StageProgress = Callable[[Stage, int, int | None], None]
CountProgress = Callable[[int, int], None]
PageProgress = Callable[[int], None]


@dataclass(frozen=True, slots=True)
class Feed:
    library: RawLibrary
    film_ids: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class CollectedLibrary:
    library: Library
    reference_failed: bool


@dataclass(frozen=True, slots=True)
class Analysis:
    profile: Profile
    photos: Mapping[int, str | None]
    reference_failed: bool


def normalize_username(username: str) -> str:
    # O nome vira pasta em disco e trecho de URL: nada é tocado antes desta conferência
    normalized = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise InputError(ErrorCode.USERNAME_INVALID)
    return normalized


def _no_progress(stage: Stage, done: int, total: int | None) -> None:
    return


class AnalysisPipeline:
    # Do usuário ao perfil. Tudo aqui bloqueia (rede síncrona, SQLite, HTML, motor), então quem tem event
    # loop chama de outra thread. Cada chamada abre a sua conexão com o catálogo; o que as análises
    # simultâneas dividem é a fila do Letterboxd e o limite de requisições do TMDB
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.letterboxd = httpx.Client(
            timeout=settings.letterboxd_timeout_seconds,
            headers={"User-Agent": USER_AGENT},
            transport=LetterboxdQueue(settings.collector_delay_seconds),
        )
        self._rate_limiter = RateLimiter(settings.tmdb.requests_per_second)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.letterboxd.close()

    @property
    def films_directory(self) -> Path:
        return self.settings.samples_directory / "films"

    @property
    def feeds_directory(self) -> Path:
        return self.settings.samples_directory / "rss"

    def analyze(
        self,
        username: str,
        refresh: bool = False,
        with_photos: bool = True,
        on_progress: StageProgress = _no_progress,
    ) -> Analysis:
        collected = self.collect(username, refresh=refresh, on_progress=on_progress)
        on_progress(Stage.READING, 0, None)
        profile = build_profile(collected.library, self.settings.analysis, load_population(self.settings))
        shown = people_shown(profile.portrait) if with_photos else ()
        return Analysis(profile, self.photos(shown), collected.reference_failed)

    def collect(
        self,
        username: str,
        refresh: bool = False,
        with_wikidata: bool = True,
        on_progress: StageProgress = _no_progress,
    ) -> CollectedLibrary:
        username = normalize_username(username)
        self._require_token()
        on_progress(Stage.FILMS, 0, None)
        self.download_list(username, refresh, lambda page: on_progress(Stage.FILMS, page, None))
        entries = read_film_list(self.films_directory, username)
        feed = self._feed(username)

        on_progress(Stage.MATCHING, 0, None)
        matches = self.match(
            [MatchRequest(entry.slug, entry.title, entry.year) for entry in entries],
            feed.film_ids if feed is not None else {},
            lambda done, total: on_progress(Stage.MATCHING, done, total),
        )
        raw = film_list_library(
            username, entries, matches.matched, feed.library if feed is not None else None
        )

        on_progress(Stage.DETAILS, 0, None)
        report, _ = self.load_films(
            [film.tmdb_id for film in raw.watched if film.tmdb_id is not None],
            with_wikidata,
            lambda done, total: on_progress(Stage.DETAILS, done, total),
        )
        library = build_library(raw, report.films)
        minimum = self.settings.analysis.minimum_distinct_films
        if len(library.films) < minimum:
            if matches.failed or report.failed:
                # Faltaram filmes porque o catálogo caiu, não porque a lista é curta
                raise InputError(ErrorCode.CATALOG_UNAVAILABLE)
            raise InputError(ErrorCode.TOO_FEW_FILMS, count=len(library.films), minimum=minimum)
        return CollectedLibrary(library=library, reference_failed=report.wikidata_failed)

    def download_list(
        self, username: str, refresh: bool = False, on_page: PageProgress | None = None
    ) -> FilmListDownload:
        # A pausa entre páginas está na fila do transporte, que vale para todas as análises
        username = normalize_username(username)
        pause = Throttle(0)
        max_pages = self.settings.collector_max_film_pages
        if not refresh:
            return download_film_list(
                username, self.films_directory, self.letterboxd, pause, max_pages, on_page
            )
        # A lista nova é baixada à parte: se o Letterboxd cair no meio, a salva continua valendo
        with TemporaryDirectory(prefix="perfil-cinefilo-") as temporary:
            download = download_film_list(
                username, Path(temporary), self.letterboxd, pause, max_pages, on_page
            )
            forget_film_list(self.films_directory, username)
            shutil.copytree(Path(temporary) / username, self.films_directory / username, dirs_exist_ok=True)
        return download

    def match(
        self,
        requests: Iterable[MatchRequest],
        confirmed: Mapping[str, int],
        on_progress: CountProgress | None = None,
    ) -> MatchReport:
        return asyncio.run(self._match(requests, confirmed, on_progress))

    def load_films(
        self, movie_ids: Iterable[int], with_wikidata: bool = True, on_progress: CountProgress | None = None
    ) -> tuple[FilmLoadReport, int]:
        # Devolve também quantas requisições o TMDB recebeu
        return asyncio.run(self._load_films(movie_ids, with_wikidata, on_progress))

    def photos(self, person_ids: Collection[int]) -> Mapping[int, str | None]:
        if not person_ids:
            return {}
        try:
            return asyncio.run(self._load_photos(person_ids))
        except Exception as error:
            # Nenhuma falha de foto derruba uma análise pronta
            logger.warning("photos unavailable error=%s", type(error).__name__)
            return {}

    def _feed(self, username: str) -> Feed | None:
        # RN-05: o RSS só traz datas, revisões e pares confirmados; se falhar, a análise segue sem eles
        cached = feed_path(self.feeds_directory, username)
        if cached.is_file() and (feed := _parse_feed(cached.read_bytes(), username)) is not None:
            return feed
        try:
            return _parse_feed(fetch_rss(username, self.letterboxd), username)
        except InputError:
            return None

    async def _match(
        self,
        requests: Iterable[MatchRequest],
        confirmed: Mapping[str, int],
        on_progress: CountProgress | None,
    ) -> MatchReport:
        store = CatalogStore.open(self.settings.catalog_path)
        try:
            # RN-14b: os pares vindos do RSS já estão confirmados e não gastam busca
            store.save_film_matches(confirmed, datetime.now(UTC))
            async with self._http() as http:
                return await match_films(
                    requests, store, self._tmdb(http), self.settings.tmdb.concurrency, on_progress=on_progress
                )
        finally:
            store.close()

    async def _load_films(
        self, movie_ids: Iterable[int], with_wikidata: bool, on_progress: CountProgress | None
    ) -> tuple[FilmLoadReport, int]:
        settings = self.settings
        store = CatalogStore.open(settings.catalog_path)
        try:
            async with (
                self._http() as tmdb_http,
                httpx.AsyncClient(timeout=settings.wikidata.timeout_seconds) as wikidata_http,
            ):
                tmdb = self._tmdb(tmdb_http)
                report = await load_films(
                    movie_ids,
                    store,
                    tmdb,
                    WikidataClient(wikidata_http, USER_AGENT) if with_wikidata else None,
                    settings.tmdb.concurrency,
                    settings.wikidata.batch_size,
                    retry_not_found_after=timedelta(days=settings.tmdb.retry_not_found_days),
                    on_progress=on_progress,
                )
                return report, tmdb.request_count
        finally:
            store.close()

    async def _load_photos(self, person_ids: Iterable[int]) -> dict[int, str | None]:
        tmdb_settings = self.settings.tmdb
        store = CatalogStore.open(self.settings.catalog_path)
        try:
            async with self._http() as http:
                return await load_photos(
                    person_ids,
                    store,
                    self._tmdb(http),
                    tmdb_settings.concurrency,
                    tmdb_settings.photos_timeout_seconds,
                )
        finally:
            store.close()

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.settings.tmdb.timeout_seconds)

    def _tmdb(self, http: httpx.AsyncClient) -> TmdbClient:
        return TmdbClient(http, self._require_token(), self._rate_limiter, self.settings.tmdb.max_attempts)

    def _require_token(self) -> str:
        if not self.settings.tmdb.read_token:
            raise TmdbAuthenticationError
        return self.settings.tmdb.read_token


def population_path(settings: Settings) -> Path:
    return settings.population_directory / "population.json"


def load_population(settings: Settings) -> Population | None:
    path = population_path(settings)
    if not path.is_file():
        return None
    return population_from_mapping(json.loads(path.read_text(encoding="utf-8")))


def _parse_feed(content: bytes, username: str) -> Feed | None:
    try:
        return Feed(library=parse_rss(content, username), film_ids=feed_film_slugs(content))
    except InputError:
        return None
