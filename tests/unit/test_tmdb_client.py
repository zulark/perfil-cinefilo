import asyncio

import httpx
import pytest
import respx

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.tmdb.client import API_BASE_URL, TmdbAuthenticationError, TmdbClient
from perfil_cinefilo.tmdb.rate_limiter import RateLimiter
from support.tmdb_payloads import movie_payload

MOVIE_URL = f"{API_BASE_URL}/movie/1398"


class RecordingSleep:
    def __init__(self) -> None:
        self.waits: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def details(responses: list[httpx.Response | Exception], max_attempts: int = 3):
    sleep = RecordingSleep()

    async def run():
        async with httpx.AsyncClient() as http:
            client = TmdbClient(http, "token-de-teste", RateLimiter(1000), max_attempts, sleep=sleep)
            return await client.movie_details(1398), client.request_count

    with respx.mock(assert_all_called=False) as router:
        route = router.get(MOVIE_URL).mock(side_effect=responses)
        result = asyncio.run(run())
        requests = [call.request for call in route.calls]
    return result, requests, sleep


def test_sends_the_token_and_the_appended_sections():
    (payload, requests), sent, _ = details([httpx.Response(200, json=movie_payload())])

    request = sent[-1]
    assert payload is not None and payload["id"] == 1398
    assert requests == 1
    assert request.headers["Authorization"] == "Bearer token-de-teste"
    assert request.url.params["append_to_response"] == "credits,keywords,translations"


def test_missing_movie_gives_none():
    (payload, _), _, _ = details([httpx.Response(404)])

    assert payload is None


def test_rate_limit_waits_for_retry_after_and_tries_again():
    (payload, requests), _, sleep = details(
        [httpx.Response(429, headers={"Retry-After": "2"}), httpx.Response(200, json=movie_payload())]
    )

    assert payload is not None
    assert requests == 2
    assert sleep.waits == [2.0]


def test_server_errors_and_network_failures_are_retried_with_backoff():
    (payload, requests), _, sleep = details(
        [httpx.Response(502), httpx.ConnectError("caiu"), httpx.Response(200, json=movie_payload())]
    )

    assert payload is not None
    assert requests == 3
    assert sleep.waits == [0.5, 1.0]


def test_gives_up_after_the_last_attempt():
    with pytest.raises(InputError) as raised:
        details([httpx.Response(503)] * 3)

    assert raised.value.code is ErrorCode.CATALOG_UNAVAILABLE


def test_rejected_token_is_a_configuration_error():
    with pytest.raises(TmdbAuthenticationError):
        details([httpx.Response(401)])


def test_rate_limiter_waits_when_the_bucket_is_empty():
    moments = iter([0.0, 0.0, 0.0, 0.0, 0.5])
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    async def run() -> None:
        limiter = RateLimiter(2, clock=lambda: next(moments), sleep=sleep)
        for _ in range(3):
            await limiter.acquire()

    asyncio.run(run())

    assert waits == [0.5]
