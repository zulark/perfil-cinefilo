import logging
import time

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from perfil_cinefilo.api.problems import problem_response
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.service.jobs import error_location
from perfil_cinefilo.texts.locale_resolution import resolve_locale

logger = logging.getLogger(__name__)

API_PREFIX = "/api/"
IMAGE_HOST = "https://image.tmdb.org"
CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'self'",
        f"img-src 'self' {IMAGE_HOST} blob: data:",
        f"connect-src 'self' {IMAGE_HOST}",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


class SafeResponses:
    # Cabeçalhos de segurança, log sem dados da pessoa e erro inesperado como problem+json
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started_at = time.perf_counter()
        is_api = str(scope["path"]).startswith(API_PREFIX)
        status = 0

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers.update(SECURITY_HEADERS)
                # O perfil não fica no cache do navegador; o front é conferido a cada visita
                headers.setdefault("Cache-Control", "no-store" if is_api else "no-cache")
            await send(message)

        try:
            await self._app(scope, receive, send_with_headers)
        except Exception as error:
            # RN-83: subir a exceção faria o servidor registrar a mensagem dela, com o que houver dentro
            logger.error("request broke error=%s at=%s", type(error).__name__, error_location(error))
            if not status:
                locale = resolve_locale(Headers(scope=scope).get("accept-language"))
                response = problem_response(InputError(ErrorCode.INTERNAL_ERROR), locale)
                await response(scope, receive, send_with_headers)
        finally:
            # O modelo da rota no lugar do caminho: nada que alguém digitou vai para o log
            route = getattr(scope.get("route"), "path", None) or ("api" if is_api else "static")
            level = logging.INFO if scope["method"] == "POST" or status >= 400 else logging.DEBUG
            milliseconds = (time.perf_counter() - started_at) * 1000
            logger.log(level, "%s %s %d %.0fms", scope["method"], route, status, milliseconds)
