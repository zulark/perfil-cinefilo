import json
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from perfil_cinefilo.analysis.axes import read_axes
from perfil_cinefilo.analysis.breakdowns import breakdown
from perfil_cinefilo.analysis.calibration import calibrate
from perfil_cinefilo.analysis.population import population_to_mapping
from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.cli.reports import (
    axes_report,
    calibration_report,
    explanation_report,
    exploration_report,
    library_summary,
    profile_report,
)
from perfil_cinefilo.domain.errors import InputError
from perfil_cinefilo.domain.library import RawLibrary
from perfil_cinefilo.ingest.feed_collector import append_usernames, collect_feeds, read_usernames
from perfil_cinefilo.ingest.letterboxd_export import read_export
from perfil_cinefilo.ingest.letterboxd_members import fetch_followers
from perfil_cinefilo.ingest.letterboxd_rss import read_rss
from perfil_cinefilo.presentation.profile_json import serialize_profile
from perfil_cinefilo.service.error_messages import error_text
from perfil_cinefilo.service.pipeline import (
    AnalysisPipeline,
    Stage,
    StageProgress,
    load_population,
    population_path,
)
from perfil_cinefilo.service.rendering import render_profile, text_bank
from perfil_cinefilo.service.samples import (
    LetterboxdBlockedError,
    download_sample_lists,
    sample_confirmed_matches,
    sample_feeds,
    sample_libraries,
    sample_match_requests,
    saved_feed,
)
from perfil_cinefilo.settings import Settings, load_settings
from perfil_cinefilo.texts.formatting import format_decimal
from perfil_cinefilo.texts.locale_resolution import resolve_locale
from perfil_cinefilo.texts.messages import Messages, load_messages
from perfil_cinefilo.tmdb.client import TmdbAuthenticationError

PROGRESS_EVERY = 500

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
        _fail(error_text(error, messages))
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
    with AnalysisPipeline(settings) as pipeline:
        report = collect_feeds(
            read_usernames(path),
            pipeline.feeds_directory,
            pipeline.letterboxd,
            settings.collector_delay_seconds,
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
        with AnalysisPipeline(settings) as pipeline:
            members = fetch_followers(
                username,
                pipeline.letterboxd,
                max_pages or settings.collector_max_follower_pages,
                settings.collector_delay_seconds,
            )
    except InputError as error:
        _fail(error_text(error, messages))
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
    _require_token(settings, messages)
    library = _library_from_rss(username, settings, messages)
    movie_ids = [film.tmdb_id for film in library.watched if film.tmdb_id is not None]
    try:
        with AnalysisPipeline(settings) as pipeline:
            report, tmdb_requests = pipeline.load_films(movie_ids, with_wikidata=not skip_wikidata)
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
    _require_token(settings, messages)
    sample = sample_feeds(settings)
    try:
        with AnalysisPipeline(settings) as pipeline:
            report, tmdb_requests = pipeline.load_films(sample.film_ids, with_wikidata=not skip_wikidata)
    except TmdbAuthenticationError:
        _fail(messages.render("cli.tokens.tmdb_invalid"))
    typer.echo(messages.render("cli.enrich.profiles", profiles=sample.feeds))
    typer.echo(
        messages.render(
            "cli.explore.coverage",
            found=len(report.films),
            total=len(sample.film_ids),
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
    rematch: Annotated[
        bool,
        typer.Option("--rematch", help="Refaz a busca de todos os filmes no TMDB (depois de mudar a regra)"),
    ] = False,
) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    _require_token(settings, messages)
    if rematch:
        store = CatalogStore.open(settings.catalog_path)
        try:
            store.forget_film_matches()
        finally:
            store.close()
    if usernames:
        names = [name.lower() for name in usernames]
    else:
        path = settings.samples_directory / "usernames.txt"
        if not path.is_file():
            _fail(messages.render("cli.collect.usernames_missing", path=path))
        names = read_usernames(path)
    with AnalysisPipeline(settings) as pipeline:
        if not skip_download:
            _download_film_lists(names, pipeline, messages)
        typer.echo(messages.render("cli.films.reading"))
        requests = sample_match_requests(pipeline, names)
        typer.echo(messages.render("cli.films.matching", films=len(requests)))
        try:
            match_report = pipeline.match(
                requests, sample_confirmed_matches(pipeline), _progress_printer(messages)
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
            report, tmdb_requests = pipeline.load_films(
                movie_ids, with_wikidata=not skip_wikidata, on_progress=_progress_printer(messages)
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


def _download_film_lists(names: list[str], pipeline: AnalysisPipeline, messages: Messages) -> None:
    typer.echo(
        messages.render(
            "cli.films.downloading",
            profiles=len(names),
            delay=format_decimal(pipeline.settings.collector_delay_seconds, messages.locale),
        )
    )
    position = 1

    def show_page(page: int) -> None:
        # Reescreve a mesma linha a cada página, para o terminal não ficar mudo num perfil grande
        prefix = f"[{position}/{len(names)}] {names[position - 1]}"
        _rewrite_line(messages.render("cli.films.page", prefix=prefix, page=page))

    try:
        for download in download_sample_lists(pipeline, names, show_page):
            _rewrite_line("")
            common = {"index": position, "total": len(names), "username": download.username}
            if download.error is not None:
                reason = error_text(download.error, messages)
                typer.echo(messages.render("cli.films.profile_failed", **common, reason=reason))
            else:
                typer.echo(
                    messages.render(
                        "cli.films.profile", **common, pages=download.pages, fetched=download.fetched
                    )
                )
            position += 1
    except LetterboxdBlockedError:
        typer.echo(messages.render("cli.films.blocked"))


def _rewrite_line(text: str) -> None:
    # Só num terminal, e no stderr: em arquivo, teste ou "--json > perfil.json" a linha vira ruído
    if not sys.stderr.isatty():
        return
    typer.echo(f"\r{text:<79}", nl=False, err=True)
    if not text:
        typer.echo("\r", nl=False, err=True)


def _progress_printer(messages: Messages) -> Callable[[int, int], None]:
    def report(done: int, total: int) -> None:
        if done % PROGRESS_EVERY == 0 or done == total:
            typer.echo(messages.render("cli.films.progress", done=done, total=total))

    return report


@app.command(
    "calibrate",
    help="Recalcula a população com as listas de filmes e os feeds da amostra, usando só o catálogo local.",
)
def calibrate_command(locale: LocaleOption = "pt-BR") -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    path = settings.samples_directory / "usernames.txt"
    if not path.is_file():
        _fail(messages.render("cli.collect.usernames_missing", path=path))
    sample = sample_libraries(settings, read_usernames(path))
    result = calibrate(sample.libraries, settings.analysis)
    population = result.population
    destination = population_path(settings)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(population_to_mapping(population), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    typer.echo(
        messages.render(
            "cli.calibrate.summary",
            used=len(sample.libraries),
            listed=sample.listed,
            skipped=sample.listed - len(sample.libraries),
            minimum=settings.analysis.minimum_distinct_films,
        )
    )
    typer.echo(messages.render("cli.calibrate.written", version=population.version, path=destination))
    typer.echo(calibration_report(result, settings.analysis, text_bank(messages.locale)))


RefreshOption = Annotated[
    bool, typer.Option("--refresh", help="Baixa a lista de filmes de novo, mesmo que já esteja salva")
]


@app.command("axes", help="Mostra os nove eixos de um perfil público comparados com a população.")
def axes(username: str, locale: LocaleOption = "pt-BR", refresh: RefreshOption = False) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    _require_token(settings, messages)
    with _reported_failures(messages), AnalysisPipeline(settings) as pipeline:
        collected = pipeline.collect(
            username, refresh=refresh, with_wikidata=False, on_progress=_page_printer(username, messages)
        )
    library = collected.library
    population = load_population(settings)
    readings = read_axes(library, settings.analysis, population)
    typer.echo(axes_report(library.username or username, readings, population, messages))


@app.command(
    "analyze", help="Gera o perfil de um usuário do Letterboxd pela lista pública de filmes e pelo RSS."
)
def analyze(
    username: str,
    locale: LocaleOption = "pt-BR",
    explain: Annotated[
        bool, typer.Option("--explain", help="Mostra todas as observações candidatas, os traços e os eixos")
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Imprime o perfil no mesmo formato da API")] = False,
    refresh: RefreshOption = False,
) -> None:
    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    _require_token(settings, messages)
    with _reported_failures(messages), AnalysisPipeline(settings) as pipeline:
        analysis = pipeline.analyze(
            username, refresh=refresh, with_photos=as_json, on_progress=_page_printer(username, messages)
        )
    if as_json:
        profile = render_profile(analysis, messages.locale, settings.unmatched_warning_share)
        typer.echo(serialize_profile(profile))
        return
    bank = text_bank(messages.locale)
    typer.echo(profile_report(analysis.profile, bank))
    if explain:
        typer.echo(explanation_report(analysis.profile, bank))


@app.command("serve", help="Sobe a API e o site local (o front fica em web/).")
def serve(
    host: Annotated[
        str | None, typer.Option("--host", help="Endereço; o padrão só aceita esta máquina")
    ] = None,
    port: Annotated[int | None, typer.Option("--port")] = None,
    locale: LocaleOption = "pt-BR",
) -> None:
    # Só este comando precisa do servidor; os outros não pagam esse import
    import uvicorn

    from perfil_cinefilo.api.app import create_app, server_log_config

    messages = load_messages(resolve_locale(locale))
    settings = load_settings()
    _require_token(settings, messages)
    host, port = host or settings.api.host, port or settings.api.port
    typer.echo(messages.render("cli.serve.listening", address=f"http://{host}:{port}"))
    # RN-83: o log de acesso do uvicorn imprime caminho e consulta; o nosso registra só o modelo da rota
    uvicorn.run(create_app(settings), host=host, port=port, access_log=False, log_config=server_log_config())


@contextmanager
def _reported_failures(messages: Messages) -> Iterator[None]:
    try:
        yield
    except InputError as error:
        _rewrite_line("")
        _fail(error_text(error, messages))
    except TmdbAuthenticationError:
        _rewrite_line("")
        _fail(messages.render("cli.tokens.tmdb_invalid"))


def _require_token(settings: Settings, messages: Messages) -> None:
    if not settings.tmdb.read_token:
        _fail(messages.render("cli.tokens.tmdb_missing"))


def _page_printer(username: str, messages: Messages) -> StageProgress:
    def report(stage: Stage, done: int, total: int | None) -> None:
        if stage is Stage.FILMS and done:
            _rewrite_line(messages.render("cli.films.page", prefix=username.lower(), page=done))
        elif not done:
            _rewrite_line("")

    return report


def _library_from_rss(username: str, settings: Settings, messages: Messages) -> RawLibrary:
    # Usa o feed já coletado, se houver, para não repetir requisições ao Letterboxd
    if (saved := saved_feed(settings, username)) is not None:
        return saved
    try:
        with AnalysisPipeline(settings) as pipeline:
            return read_rss(username, pipeline.letterboxd)
    except InputError as error:
        _fail(error_text(error, messages))


def _fail(message: str) -> NoReturn:
    typer.echo(message, err=True)
    raise typer.Exit(code=1)
