import asyncio
from http import HTTPStatus
from typing import Any, cast

import httpx

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.tmdb.rate_limiter import RateLimiter, Sleep

API_BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p"
DETAILS_APPENDIX = "credits,keywords,translations"
RETRYABLE_STATUSES = frozenset({HTTPStatus.TOO_MANY_REQUESTS, *range(500, 600)})
MAXIMUM_RETRY_WAIT_SECONDS = 30.0

Payload = dict[str, Any]


class TmdbAuthenticationError(Exception):
    pass


class TmdbClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        read_token: str,
        rate_limiter: RateLimiter,
        max_attempts: int,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._http = http
        self._headers = {"Authorization": f"Bearer {read_token}", "Accept": "application/json"}
        self._rate_limiter = rate_limiter
        self._max_attempts = max_attempts
        self._sleep = sleep
        self.request_count = 0

    async def movie_details(self, movie_id: int) -> Payload | None:
        params = {"append_to_response": DETAILS_APPENDIX, "language": "en-US"}
        return await self._get(f"{API_BASE_URL}/movie/{movie_id}", params)

    async def person_details(self, person_id: int) -> Payload | None:
        return await self._get(f"{API_BASE_URL}/person/{person_id}", {"language": "en-US"})

    async def search_movies(self, query: str, **filters: int) -> list[Payload]:
        params = {"query": query, "include_adult": "false"} | {
            name: str(value) for name, value in filters.items()
        }
        payload = await self._get(f"{API_BASE_URL}/search/movie", params)
        results = cast(list[Any], (payload or {}).get("results") or [])
        return [cast(Payload, result) for result in results if isinstance(result, dict)]

    async def _get(self, url: str, params: dict[str, str]) -> Payload | None:
        for attempt in range(1, self._max_attempts + 1):
            await self._rate_limiter.acquire()
            self.request_count += 1
            try:
                response = await self._http.get(url, params=params, headers=self._headers)
            except httpx.TransportError:
                await self._wait_before_retry(attempt, None)
                continue
            if response.status_code == HTTPStatus.OK:
                payload: Payload = response.json()
                return payload
            if response.status_code == HTTPStatus.NOT_FOUND:
                return None
            if response.status_code == HTTPStatus.UNAUTHORIZED:
                raise TmdbAuthenticationError
            if response.status_code not in RETRYABLE_STATUSES:
                break
            await self._wait_before_retry(attempt, response.headers.get("Retry-After"))
        raise InputError(ErrorCode.CATALOG_UNAVAILABLE)

    async def _wait_before_retry(self, attempt: int, retry_after: str | None) -> None:
        if attempt >= self._max_attempts:
            return
        try:
            wait = float(retry_after) if retry_after else 0.5 * 2 ** (attempt - 1)
        except ValueError:
            wait = 0.5 * 2 ** (attempt - 1)
        await self._sleep(min(wait, MAXIMUM_RETRY_WAIT_SECONDS))


def poster_url(poster_path: str, width: str = "w342") -> str:
    return f"{IMAGE_BASE_URL}/{width}{poster_path}"
