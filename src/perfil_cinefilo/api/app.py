import logging
import mimetypes
import sqlite3
from functools import partial
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from perfil_cinefilo import __version__
from perfil_cinefilo.api.middleware import SafeResponses
from perfil_cinefilo.api.problems import messages_for, problem_response
from perfil_cinefilo.api.schemas import (
    AnalysisBody,
    AnalysisRequest,
    CatalogBody,
    ErrorBody,
    HealthBody,
    ProgressBody,
    VersionsBody,
)
from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.service.error_messages import error_text
from perfil_cinefilo.service.jobs import AnalysisJobs, AnalysisSnapshot, Analyze
from perfil_cinefilo.service.pipeline import AnalysisPipeline, load_population
from perfil_cinefilo.service.rendering import analyze_in_every_locale
from perfil_cinefilo.service.versions import ENGINE_VERSION, TEXTS_VERSION
from perfil_cinefilo.settings import Settings
from perfil_cinefilo.texts.locale_resolution import resolve_locale

# O registro do Windows às vezes diz que .js é texto puro, e com nosniff o navegador recusa o módulo
STATIC_MEDIA_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".webmanifest": "application/manifest+json",
}


def create_app(settings: Settings, analyze: Analyze | None = None) -> FastAPI:
    _silence_request_urls()
    # Cria o esquema antes de existirem análises simultâneas abrindo o catálogo
    CatalogStore.open(settings.catalog_path).close()
    jobs = AnalysisJobs(
        analyze or partial(analyze_in_every_locale, AnalysisPipeline(settings)),
        max_simultaneous=settings.api.max_simultaneous_analyses,
        max_finished=settings.api.max_finished_analyses,
        finished_lifetime_seconds=settings.api.finished_analysis_minutes * 60,
    )
    # A política de conteúdo só aceita scripts daqui, e as páginas de documentação usam um CDN
    app = FastAPI(
        title="Lettergraph",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(SafeResponses)
    _add_error_handlers(app)

    @app.post("/api/analyses", status_code=HTTPStatus.ACCEPTED, response_model=AnalysisBody)
    async def start_analysis(body: AnalysisRequest, request: Request, response: Response) -> Any:
        locale = _locale(request, body.locale)
        try:
            snapshot = jobs.start(body.username, locale, body.refresh)
        except InputError as error:
            return problem_response(error, locale)
        response.headers["Location"] = f"/api/analyses/{snapshot.identifier}"
        return _analysis_body(snapshot, locale)

    @app.get("/api/analyses/{identifier}", response_model=AnalysisBody)
    async def read_analysis(identifier: str, request: Request, locale: str | None = None) -> Any:
        try:
            snapshot = jobs.get(identifier)
        except InputError as error:
            return problem_response(error, _locale(request, locale))
        return _analysis_body(snapshot, resolve_locale(locale) if locale else snapshot.locale)

    @app.get("/api/health", response_model=HealthBody)
    def read_health(request: Request, locale: str | None = None) -> Any:
        # Sem async: a consulta ao SQLite roda numa thread do FastAPI
        try:
            store = CatalogStore.open(settings.catalog_path)
            try:
                films = store.film_count()
            finally:
                store.close()
        except sqlite3.Error:
            return problem_response(InputError(ErrorCode.CATALOG_UNAVAILABLE), _locale(request, locale))
        population = load_population(settings)
        return HealthBody(
            status="ok",
            versions=VersionsBody(
                engine=ENGINE_VERSION,
                population=population.version if population else None,
                texts=TEXTS_VERSION,
            ),
            catalog=CatalogBody(films=films),
        )

    for extension, media_type in STATIC_MEDIA_TYPES.items():
        mimetypes.add_type(media_type, extension)
    if settings.web_directory.is_dir():
        app.mount("/", StaticFiles(directory=settings.web_directory, html=True), name="web")
    return app


def server_log_config() -> dict[str, Any]:
    # O padrão do uvicorn mais os logs do projeto, no mesmo formato
    from uvicorn.config import LOGGING_CONFIG

    own_logger = {"handlers": ["default"], "level": "INFO", "propagate": False}
    return {**LOGGING_CONFIG, "loggers": {**LOGGING_CONFIG["loggers"], "perfil_cinefilo": own_logger}}


def _silence_request_urls() -> None:
    # RN-83: o httpx registra a URL inteira de cada requisição, com o usuário e os títulos buscados
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def _add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, _: RequestValidationError) -> Response:
        return problem_response(InputError(ErrorCode.REQUEST_INVALID), _locale(request))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> Response:
        code = (
            ErrorCode.PAGE_NOT_FOUND
            if error.status_code == HTTPStatus.NOT_FOUND
            else ErrorCode.REQUEST_INVALID
            if error.status_code < HTTPStatus.INTERNAL_SERVER_ERROR
            else ErrorCode.INTERNAL_ERROR
        )
        headers = dict(error.headers) if error.headers else None
        return problem_response(InputError(code), _locale(request), error.status_code, headers)


def _locale(request: Request, choice: str | None = None) -> Locale:
    # RN-67: a escolha da pessoa vence o idioma do navegador
    return resolve_locale(
        choice or request.query_params.get("locale") or request.headers.get("accept-language")
    )


def _analysis_body(snapshot: AnalysisSnapshot, locale: Locale) -> AnalysisBody:
    failure = snapshot.failure
    return AnalysisBody(
        id=snapshot.identifier,
        username=snapshot.username,
        status=snapshot.status.value,
        stage=snapshot.stage.value,
        progress=ProgressBody(done=snapshot.done, total=snapshot.total),
        profile=snapshot.profiles.get(locale),
        error=ErrorBody(code=failure.code.value, message=error_text(failure, messages_for(locale)))
        if failure
        else None,
    )
