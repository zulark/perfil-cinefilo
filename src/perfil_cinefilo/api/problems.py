from functools import cache
from http import HTTPStatus

from fastapi.responses import JSONResponse

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.service.error_messages import error_text
from perfil_cinefilo.texts.messages import Messages, load_messages

PROBLEM_MEDIA_TYPE = "application/problem+json"
RETRY_AFTER_SECONDS = 30
STATUS_BY_CODE = {
    ErrorCode.USERNAME_INVALID: HTTPStatus.UNPROCESSABLE_CONTENT,
    ErrorCode.REQUEST_INVALID: HTTPStatus.UNPROCESSABLE_CONTENT,
    ErrorCode.TOO_MANY_ANALYSES: HTTPStatus.TOO_MANY_REQUESTS,
    ErrorCode.ANALYSIS_NOT_FOUND: HTTPStatus.NOT_FOUND,
    ErrorCode.PAGE_NOT_FOUND: HTTPStatus.NOT_FOUND,
    ErrorCode.CATALOG_UNAVAILABLE: HTTPStatus.SERVICE_UNAVAILABLE,
}


@cache
def messages_for(locale: Locale) -> Messages:
    return load_messages(locale)


def problem_response(
    error: InputError, locale: Locale, status: int | None = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    # RFC 9457: "code" é estável para o front decidir, "detail" já vem no idioma da pessoa
    status = status or STATUS_BY_CODE.get(error.code, HTTPStatus.INTERNAL_SERVER_ERROR)
    if error.code is ErrorCode.TOO_MANY_ANALYSES:
        headers = {**(headers or {}), "Retry-After": str(RETRY_AFTER_SECONDS)}
    return JSONResponse(
        {
            "type": "about:blank",
            "title": HTTPStatus(status).phrase,
            "status": int(status),
            "code": error.code.value,
            "detail": error_text(error, messages_for(locale)),
        },
        status_code=status,
        headers=headers,
        media_type=PROBLEM_MEDIA_TYPE,
    )
