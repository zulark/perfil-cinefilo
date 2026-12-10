import asyncio
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, NoReturn

import httpx
import typer

from perfil_cinefilo import __version__
from perfil_cinefilo.analysis.axes import read_axes
from perfil_cinefilo.analysis.breakdowns import breakdown
from perfil_cinefilo.analysis.calibration import calibrate
from perfil_cinefilo.analysis.engine import build_profile
from perfil_cinefilo.analysis.population import Population, population_from_mapping, population_to_mapping
from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.catalog.wikidata import WikidataClient
from perfil_cinefilo.cli.reports import (
    axes_report,
    calibration_report,
    exploration_report,
    library_summary,
    profile_report,
)
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.library import Library, Mode, RawLibrary
from perfil_cinefilo.enrich.films import FilmLoadReport, load_films
from perfil_cinefilo.enrich.library import build_library
from perfil_cinefilo.enrich.matching import MatchReport, MatchRequest, match_films
from perfil_cinefilo.ingest.feed_collector import append_usernames, collect_feeds, feed_path, read_usernames
from perfil_cinefilo.ingest.letterboxd_export import read_export
from perfil_cinefilo.ingest.letterboxd_films import Throttle, download_film_list, read_film_list
from perfil_cinefilo.ingest.letterboxd_members import fetch_followers
from perfil_cinefilo.ingest.letterboxd_rss import feed_film_slugs, parse_rss, read_rss
from perfil_cinefilo.settings import Settings, load_settings
from perfil_cinefilo.texts.locale_resolution import resolve_locale
from perfil_cinefilo.texts.messages import Messages, load_messages
from perfil_cinefilo.tmdb.client import TmdbAuthenticationError, TmdbClient
from perfil_cinefilo.tmdb.rate_limiter import RateLimiter

USER_AGENT = f"perfil-cinefilo/{__version__} (projeto pessoal)"
PROGRESS_EVERY = 500
LETTERBOXD_FAILURES_BEFORE_STOPPING = 3

app = typer.Typer(no_args_is_help=True, add_completion=False)
LocaleOption = Annotated[str, typer.Option("--locale", help="pt-BR ou en")]


@app.callback()
def main() -> None:
    # O console do Windows nem sempre usa UTF-8; estrelas e barras precisam dele
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", "") or "").casefold().replace("-", "")
        reconfigure = getattr(stream, "reconfigure", None)
        if encoding != "utf8" and reconfigure is not None:
            reconfigure(encoding="utf-8")


@app.command("inspect-export", help="Lê uma exportação do Letterboxd e mostra um resumo.")
def inspect_export(path: Path, locale: LocaleOption = "pt-BR") -> None:
    messages = load_messages(resolve_locale(locale))
    if not path.is_file():
        _fail(messages.render("cli.file_not_found", path=path))
    try:
        library = read_export(path.read_bytes(), load_settings().export_limits)
    except InputError as error:
        _fail(messages.render_error(error))
    typer.echo(library_summary(library, messages, messages.render("cli.summary.title_export")))


@app.command("inspect-rss", help="Lê o RSS público de um usuário do Letterboxd e mostra um resumo.")
def inspect_rss(username: str, locale: LocaleOption = "pt-BR") -> None:
    messages = load_messages(resolve_locale(locale))
    library = _library_from_rss(username, load_settings(), messages)
    typer.echo(library_summary(library, messages, messages.render("cli.summary.title_feed")))


@app.command(
    "collect-rss", help="Baixa e guarda o RSS de uma lista de perfis públicos, com pausa entre eles."
)
def collect_rss(
    usernames_file: Annotated[Path | None, typer.Argument(help="Um usuário por linha")] = None,
    locale: LocaleOption = "pt-BR",
) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    path = usernames_file or settings.samples_directory / "usernames.txt"
    if not path.is_file():
        _fail(messages.render("cli.collect.usernames_missing", path=path))
    with _letterboxd_client(settings) as client:
        report = collect_feeds(
            read_usernames(path), settings.samples_directory / "rss", client, settings.collector_delay_seconds
        )
    typer.echo(
        messages.render(
            "cli.collect.summary",
            fetched=len(report.fetched),
            cached=len(report.cached),
            not_found=len(report.not_found),
            invalid=len(report.invalid),
            failed=len(report.failed),
        )
    )
    if report.not_found:
        typer.echo(messages.render("cli.collect.not_found_list", usernames=", ".join(report.not_found)))
    if report.failed:
        typer.echo(messages.render("cli.collect.failed_list", usernames=", ".join(report.failed)))


@app.command(
    "collect-followers", help="Acrescenta à lista de usuários os seguidores ativos de um perfil público."
)
def collect_followers(
    username: str,
    locale: LocaleOption = "pt-BR",
    min_films: Annotated[int | None, typer.Option("--min-films", help="Mínimo de filmes marcados")] = None,
    max_pages: Annotated[int | None, typer.Option("--max-pages", help="Páginas de 25 seguidores")] = None,
) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    minimum = settings.collector_min_watched_films if min_films is None else min_films
    try:
        with _letterboxd_client(settings) as client:
            members = fetch_followers(
                username,
                client,
                max_pages or settings.collector_max_follower_pages,
                settings.collector_delay_seconds,
            )
    except InputError as error:
        _fail(messages.render_error(error))
    active = [member.username for member in members if member.watched_count >= minimum]
    path = settings.samples_directory / "usernames.txt"
    header = messages.render("cli.followers.header", username=username.lower(), min_films=minimum)
    added = append_usernames(path, active, header)
    typer.echo(
        messages.render(
            "cli.followers.summary",
            members=len(members),
            min_films=minimum,
            active=len(active),
            added=len(added),
        )
    )
    typer.echo(messages.render("cli.followers.next_step", path=path))


@app.command(
    "explore-rss", help="Enriquece o RSS de um perfil com TMDB e Wikidata e mostra as distribuições."
)
def explore_rss(
    username: str,
    locale: LocaleOption = "pt-BR",
    limit: Annotated[int, typer.Option("--limit", help="Itens por seção")] = 8,
    skip_wikidata: Annotated[bool, typer.Option("--skip-wikidata")] = False,
) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    if not settings.tmdb.read_token:
        _fail(messages.render("cli.tokens.tmdb_missing"))
    library = _library_from_rss(username, settings, messages)
    movie_ids = [film.tmdb_id for film in library.watched if film.tmdb_id is not None]
    try:
        report, tmdb_requests = asyncio.run(_load_films(movie_ids, settings, skip_wikidata))
    except TmdbAuthenticationError:
        _fail(messages.render("cli.tokens.tmdb_invalid"))
    typer.echo(
        exploration_report(
            username=library.username or username,
            total=len(movie_ids),
            report=report,
            tmdb_requests=tmdb_requests,
            film_breakdown=breakdown(report.films.values(), settings.analysis.movement_rule),
            messages=messages,
            limit=limit,
        )
    )


@app.command("enrich-samples", help="Busca no TMDB e no Wikidata todos os filmes dos feeds já coletados.")
def enrich_samples(
    locale: LocaleOption = "pt-BR",
    skip_wikidata: Annotated[bool, typer.Option("--skip-wikidata")] = False,
) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    if not settings.tmdb.read_token:
        _fail(messages.render("cli.tokens.tmdb_missing"))
    feeds = sorted((settings.samples_directory / "rss").glob("*.xml"))
    movie_ids: set[int] = set()
    for feed in feeds:
        try:
            library = parse_rss(feed.read_bytes(), feed.stem)
        except InputError:
            continue
        movie_ids.update(film.tmdb_id for film in library.watched if film.tmdb_id is not None)
    try:
        report, tmdb_requests = asyncio.run(_load_films(sorted(movie_ids), settings, skip_wikidata))
    except TmdbAuthenticationError:
        _fail(messages.render("cli.tokens.tmdb_invalid"))
    typer.echo(messages.render("cli.enrich.profiles", profiles=len(feeds)))
    typer.echo(
        messages.render(
            "cli.explore.coverage",
            found=len(report.films),
            total=len(movie_ids),
            unavailable=len(report.unavailable),
            failed=len(report.failed),
        )
    )
    typer.echo(messages.render("cli.explore.requests", tmdb=tmdb_requests, wikidata=report.wikidata_checked))
    if report.wikidata_failed:
        typer.echo(messages.render("cli.explore.wikidata_failed"))


@app.command(
    "collect-films",
    help="Baixa a lista pública de filmes de cada perfil da amostra, casa com o TMDB e enriquece o catálogo. "
    "Pode ser interrompido com Ctrl+C e rodado de novo: continua de onde parou.",
)
def collect_films(
    usernames: Annotated[
        list[str] | None, typer.Argument(help="Perfis; sem nenhum, usa data/samples/usernames.txt")
    ] = None,
    locale: LocaleOption = "pt-BR",
    skip_download: Annotated[
        bool, typer.Option("--skip-download", help="Só casa e enriquece o que já foi baixado")
    ] = False,
    skip_wikidata: Annotated[bool, typer.Option("--skip-wikidata")] = False,
) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    if not settings.tmdb.read_token:
        _fail(messages.render("cli.tokens.tmdb_missing"))
    if usernames:
        names = [name.lower() for name in usernames]
    else:
        path = settings.samples_directory / "usernames.txt"
        if not path.is_file():
            _fail(messages.render("cli.collect.usernames_missing", path=path))
        names = read_usernames(path)
    directory = settings.samples_directory / "films"
    if not skip_download:
        _download_film_lists(names, directory, settings, messages)

    requests: dict[str, MatchRequest] = {}
    for username in names:
        for entry in read_film_list(directory, username):
            requests.setdefault(entry.slug, MatchRequest(entry.slug, entry.title, entry.year))
    typer.echo(messages.render("cli.films.matching", films=len(requests)))
    try:
        match_report = asyncio.run(
            _match_films(list(requests.values()), settings, _progress_printer(messages))
        )
        typer.echo(
            messages.render(
                "cli.films.matched",
                matched=len(match_report.matched),
                total=len(requests),
                searched=match_report.searched,
                failed=len(match_report.failed),
            )
        )
        movie_ids = sorted(set(match_report.matched.values()))
        typer.echo(messages.render("cli.films.enriching", films=len(movie_ids)))
        report, tmdb_requests = asyncio.run(
            _load_films(movie_ids, settings, skip_wikidata, _progress_printer(messages))
        )
    except TmdbAuthenticationError:
        _fail(messages.render("cli.tokens.tmdb_invalid"))
    typer.echo(
        messages.render(
            "cli.explore.coverage",
            found=len(report.films),
            total=len(movie_ids),
            unavailable=len(report.unavailable),
            failed=len(report.failed),
        )
    )
    typer.echo(messages.render("cli.explore.requests", tmdb=tmdb_requests, wikidata=report.wikidata_checked))
    if report.wikidata_failed:
        typer.echo(messages.render("cli.explore.wikidata_failed"))
    typer.echo(messages.render("cli.films.done"))


def _download_film_lists(names: list[str], directory: Path, settings: Settings, messages: Messages) -> None:
    throttle = Throttle(settings.collector_delay_seconds)
    unavailable_in_a_row = 0
    with _letterboxd_client(settings) as client:
        for index, username in enumerate(names, start=1):
            try:
                download = download_film_list(
                    username, directory, client, throttle, settings.collector_max_film_pages
                )
            except InputError as error:
                typer.echo(
                    messages.render(
                        "cli.films.profile_failed",
                        index=index,
                        total=len(names),
                        username=username,
                        reason=messages.render_error(error),
                    )
                )
                unavailable = error.code is ErrorCode.LETTERBOXD_UNAVAILABLE
                unavailable_in_a_row = unavailable_in_a_row + 1 if unavailable else 0
                if unavailable_in_a_row >= LETTERBOXD_FAILURES_BEFORE_STOPPING:
                    # Várias recusas seguidas indicam bloqueio; insistir só piora
                    typer.echo(messages.render("cli.films.blocked"))
                    return
                continue
            unavailable_in_a_row = 0
            typer.echo(
                messages.render(
                    "cli.films.profile",
                    index=index,
                    total=len(names),
                    username=username,
                    pages=download.pages,
                    fetched=download.fetched,
                )
            )


async def _match_films(
    requests: list[MatchRequest], settings: Settings, on_progress: Callable[[int, int], None]
) -> MatchReport:
    token = settings.tmdb.read_token
    assert token is not None
    seeds: dict[str, int | None] = {}
    for feed in sorted((settings.samples_directory / "rss").glob("*.xml")):
        try:
            seeds.update(feed_film_slugs(feed.read_bytes()))
        except InputError:
            continue
    store = CatalogStore.open(settings.catalog_path)
    try:
        # Os pares vindos do RSS já estão confirmados e não gastam busca
        store.save_film_matches(seeds, datetime.now(UTC))
        async with httpx.AsyncClient(timeout=settings.tmdb.timeout_seconds) as http:
            tmdb = TmdbClient(
                http, token, RateLimiter(settings.tmdb.requests_per_second), settings.tmdb.max_attempts
            )
            return await match_films(
                requests, store, tmdb, settings.tmdb.concurrency, on_progress=on_progress
            )
    finally:
        store.close()


def _progress_printer(messages: Messages) -> Callable[[int, int], None]:
    def report(done: int, total: int) -> None:
        if done % PROGRESS_EVERY == 0 or done == total:
            typer.echo(messages.render("cli.films.progress", done=done, total=total))

    return report


@app.command("calibrate-quick", help="Recalcula a população do modo rápido com os feeds e o catálogo locais.")
def calibrate_quick(locale: LocaleOption = "pt-BR") -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    config = settings.analysis
    minimum = config.minimum_distinct_films[Mode.QUICK]
    feeds = sorted((settings.samples_directory / "rss").glob("*.xml"))
    libraries: list[Library] = []
    store = CatalogStore.open(settings.catalog_path)
    try:
        for feed in feeds:
            try:
                raw = parse_rss(feed.read_bytes(), feed.stem)
            except InputError:
                continue
            ids = [film.tmdb_id for film in raw.watched if film.tmdb_id is not None]
            library = build_library(raw, store.films(ids))
            if len(library.films) >= minimum:
                libraries.append(library)
    finally:
        store.close()
    result = calibrate(libraries, config, Mode.QUICK)
    population = result.population
    destination = settings.population_directory / f"{Mode.QUICK.value}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(population_to_mapping(population), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    typer.echo(
        messages.render(
            "cli.calibrate.summary",
            used=len(libraries),
            feeds=len(feeds),
            skipped=len(feeds) - len(libraries),
            minimum=minimum,
        )
    )
    typer.echo(messages.render("cli.calibrate.written", version=population.version, path=destination))
    typer.echo(calibration_report(result, config, messages))


@app.command(
    "axes", help="Mostra os nove eixos de um perfil público comparados com a população do modo rápido."
)
def axes(username: str, locale: LocaleOption = "pt-BR") -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    library = _enriched_library(username, settings, messages, with_wikidata=False)
    population = _load_population(settings, library.mode)
    readings = read_axes(library, settings.analysis, population)
    typer.echo(axes_report(library.username or username, readings, population, messages))


@app.command("analyze", help="Gera o perfil de um usuário do Letterboxd pelo RSS público.")
def analyze(
    username: str,
    locale: LocaleOption = "pt-BR",
    explain: Annotated[
        bool, typer.Option("--explain", help="Mostra todas as observações candidatas")
    ] = False,
) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    library = _enriched_library(username, settings, messages)
    profile = build_profile(library, settings.analysis, _load_population(settings, library.mode))
    typer.echo(profile_report(profile, messages, explain))


def _enriched_library(
    username: str, settings: Settings, messages: Messages, with_wikidata: bool = True
) -> Library:
    if not settings.tmdb.read_token:
        _fail(messages.render("cli.tokens.tmdb_missing"))
    raw = _library_from_rss(username, settings, messages)
    movie_ids = [film.tmdb_id for film in raw.watched if film.tmdb_id is not None]
    try:
        report, _ = asyncio.run(_load_films(movie_ids, settings, skip_wikidata=not with_wikidata))
    except TmdbAuthenticationError:
        _fail(messages.render("cli.tokens.tmdb_invalid"))
    library = build_library(raw, report.films)
    minimum = settings.analysis.minimum_distinct_films[library.mode]
    if len(library.films) < minimum:
        _fail(messages.render("cli.axes.too_few_films", count=len(library.films), minimum=minimum))
    return library


def _load_population(settings: Settings, mode: Mode) -> Population | None:
    population_file = settings.population_directory / f"{mode.value}.json"
    if not population_file.is_file():
        return None
    return population_from_mapping(json.loads(population_file.read_text(encoding="utf-8")))


def _library_from_rss(username: str, settings: Settings, messages: Messages) -> RawLibrary:
    # Usa o feed já coletado, se houver, para não repetir requisições ao Letterboxd
    cached_feed = feed_path(settings.samples_directory / "rss", username)
    try:
        if cached_feed.is_file():
            return parse_rss(cached_feed.read_bytes(), username)
        with _letterboxd_client(settings) as client:
            return read_rss(username, client)
    except InputError as error:
        _fail(messages.render_error(error))


async def _load_films(
    movie_ids: list[int],
    settings: Settings,
    skip_wikidata: bool,
    on_progress: Callable[[int, int], None] | None = None,
) -> tuple[FilmLoadReport, int]:
    token = settings.tmdb.read_token
    assert token is not None
    store = CatalogStore.open(settings.catalog_path)
    try:
        async with (
            httpx.AsyncClient(timeout=settings.tmdb.timeout_seconds) as tmdb_http,
            httpx.AsyncClient(timeout=settings.wikidata.timeout_seconds) as wikidata_http,
        ):
            tmdb = TmdbClient(
                tmdb_http, token, RateLimiter(settings.tmdb.requests_per_second), settings.tmdb.max_attempts
            )
            wikidata = None if skip_wikidata else WikidataClient(wikidata_http, USER_AGENT)
            report = await load_films(
                movie_ids,
                store,
                tmdb,
                wikidata,
                settings.tmdb.concurrency,
                settings.wikidata.batch_size,
                retry_not_found_after=timedelta(days=settings.tmdb.retry_not_found_days),
                on_progress=on_progress,
            )
            return report, tmdb.request_count
    finally:
        store.close()


def _letterboxd_client(settings: Settings) -> httpx.Client:
    return httpx.Client(timeout=settings.letterboxd_timeout_seconds, headers={"User-Agent": USER_AGENT})


def _fail(message: str) -> NoReturn:
    typer.echo(message, err=True)
    raise typer.Exit(code=1)
