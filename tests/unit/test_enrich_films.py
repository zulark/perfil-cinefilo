import asyncio
from datetime import UTC, datetime

import httpx
import respx

from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.catalog.wikidata import SPARQL_ENDPOINT, WikidataClient
from perfil_cinefilo.enrich.films import FilmLoadReport, load_films
from perfil_cinefilo.tmdb.client import API_BASE_URL, TmdbClient
from perfil_cinefilo.tmdb.rate_limiter import RateLimiter
from support.tmdb_payloads import movie_payload, sparql_response


async def no_wait(_: float) -> None:
    return None


def run_load(
    store: CatalogStore, movie_ids: list[int], wikidata_responses: list[httpx.Response] | None
) -> tuple[FilmLoadReport, int]:
    async def run():
        async with httpx.AsyncClient() as http:
            tmdb = TmdbClient(http, "token", RateLimiter(1000), max_attempts=2, sleep=no_wait)
            wikidata = WikidataClient(http, "teste") if wikidata_responses is not None else None
            report = await load_films(
                movie_ids,
                store,
                tmdb,
                wikidata,
                concurrency=4,
                wikidata_batch_size=50,
                clock=lambda: datetime(2026, 12, 10, tzinfo=UTC),
            )
            return report, tmdb.request_count

    with respx.mock(assert_all_called=False) as router:
        router.get(f"{API_BASE_URL}/movie/1398").mock(
            return_value=httpx.Response(200, json=movie_payload(1398))
        )
        router.get(f"{API_BASE_URL}/movie/655").mock(
            return_value=httpx.Response(200, json=movie_payload(655))
        )
        router.get(f"{API_BASE_URL}/movie/404").mock(return_value=httpx.Response(404))
        router.get(f"{API_BASE_URL}/movie/18").mock(
            return_value=httpx.Response(200, json=movie_payload(18, adult=True))
        )
        router.get(f"{API_BASE_URL}/movie/500").mock(return_value=httpx.Response(500))
        if wikidata_responses is not None:
            router.post(SPARQL_ENDPOINT).mock(side_effect=wikidata_responses)
        return asyncio.run(run())


def empty_wikidata() -> list[httpx.Response]:
    return [httpx.Response(200, json=sparql_response([])) for _ in range(4)]


def test_first_load_fetches_only_what_is_missing_and_sorts_out_failures():
    store = CatalogStore.in_memory()

    report, requests = run_load(store, [1398, 655, 404, 18, 500], None)

    assert set(report.films) == {1398, 655}
    assert report.unavailable == {404, 18}
    assert report.failed == {500}
    assert report.fetched_from_tmdb == 4
    assert requests == 6


def test_second_load_makes_no_tmdb_requests():
    store = CatalogStore.in_memory()
    run_load(store, [1398, 655, 404, 18], empty_wikidata())

    report, requests = run_load(store, [1398, 655, 404, 18], [])

    assert requests == 0
    assert report.fetched_from_tmdb == 0
    assert report.wikidata_checked == 0
    assert set(report.films) == {1398, 655}


def test_failed_films_are_tried_again_next_time():
    store = CatalogStore.in_memory()
    run_load(store, [500], None)

    _, requests = run_load(store, [500], None)

    assert requests == 2


def test_wikidata_failure_keeps_the_films():
    store = CatalogStore.in_memory()

    report, _ = run_load(store, [1398], [httpx.Response(503)])

    assert report.wikidata_failed
    assert set(report.films) == {1398}
    assert store.wikidata_unchecked([1398]) == {1398}
