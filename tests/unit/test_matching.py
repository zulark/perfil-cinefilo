import asyncio
from datetime import UTC, datetime
from typing import Any

import httpx
import respx

from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.enrich.matching import MatchRequest, choose_match, match_films, normalize_title
from perfil_cinefilo.tmdb.client import API_BASE_URL, TmdbClient
from perfil_cinefilo.tmdb.rate_limiter import RateLimiter

SEARCH_URL = f"{API_BASE_URL}/search/movie"


def result(
    movie_id: int, title: str, date: str, votes: int = 100, original: str | None = None
) -> dict[str, Any]:
    return {
        "id": movie_id,
        "title": title,
        "original_title": original or title,
        "release_date": date,
        "vote_count": votes,
    }


def test_rn11_normalize_title():
    assert normalize_title("  Amélie — O Fabuloso Destino!  ") == "amelie o fabuloso destino"
    assert normalize_title("Fast & Furious") == normalize_title("Fast and Furious")


def test_rn12_title_must_match_and_year_stays_within_one():
    results = [
        result(1, "Stalker", "1979-05-25", votes=2000),
        result(3, "Stalker Returns", "1979-01-01", votes=50000),
    ]

    assert choose_match(results, "Stalker", 1979) == 1
    assert choose_match(results, "Stalker", 1980) == 1
    assert choose_match(results, "Stalker", 1990) is None


def test_rn12_exact_year_wins_between_similar_films():
    results = [result(1, "Stalker", "1979-05-25", votes=200), result(2, "Stalker", "1980-01-01", votes=300)]

    assert choose_match(results, "Stalker", 1979) == 1


def test_rn12_famous_film_from_the_next_year_beats_an_obscure_namesake():
    # O Letterboxd usa o ano do festival; o TMDB, o do lançamento comercial
    results = [
        result(1, "Talk to Me", "2022-07-01", votes=3),
        result(2, "Talk to Me", "2023-07-28", votes=4000),
    ]

    assert choose_match(results, "Talk to Me", 2022) == 2


def test_rn12_original_title_also_counts():
    assert choose_match([result(7, "The Mirror", "1975-03-07", original="Зеркало")], "Зеркало", 1975) == 7


def test_rn14_ambiguous_homonyms_stay_unmatched():
    tied = [result(1, "River", "2026-01-01", votes=3), result(2, "River", "2026-05-01", votes=2)]
    clear = [result(1, "River", "2026-01-01", votes=900), result(2, "River", "2026-05-01", votes=2)]

    assert choose_match(tied, "River", 2026) is None
    assert choose_match(clear, "River", 2026) == 1


def run_matching(store: CatalogStore, requests: list[MatchRequest]):
    async def run():
        async with httpx.AsyncClient() as http:
            tmdb = TmdbClient(http, "token", RateLimiter(1000), max_attempts=2)
            report = await match_films(
                requests, store, tmdb, concurrency=2, clock=lambda: datetime(2026, 12, 10, tzinfo=UTC)
            )
            return report, tmdb.request_count

    return asyncio.run(run())


def test_rn13_each_film_is_searched_once_and_cached():
    store = CatalogStore.in_memory()
    store.save_film_matches({"paris-texas": 655}, datetime(2026, 1, 1, tzinfo=UTC))
    requests = [
        MatchRequest("stalker", "Stalker", 1979),
        MatchRequest("nada", "Filme Que Não Existe", 2001),
        MatchRequest("paris-texas", "Paris, Texas", 1984),
        MatchRequest("sem-ano", "Sem Ano", None),
    ]
    with respx.mock(assert_all_called=False) as router:
        router.get(SEARCH_URL, params={"query": "Stalker"}).mock(
            return_value=httpx.Response(200, json={"results": [result(1398, "Stalker", "1979-05-25")]})
        )
        router.get(SEARCH_URL).mock(return_value=httpx.Response(200, json={"results": []}))
        report, requests_made = run_matching(store, requests)
        again, requests_again = run_matching(store, requests)

    assert report.matched == {"stalker": 1398, "paris-texas": 655}
    assert report.unmatched == {"nada", "sem-ano"}
    assert report.searched == 3
    # Duas buscas por filme (com ano e sem ano), mais uma por ano de lançamento se nada aparecer
    assert requests_made == 5
    assert (again.matched, again.searched, requests_again) == (report.matched, 0, 0)


def test_failed_searches_are_retried_next_time():
    store = CatalogStore.in_memory()
    with respx.mock as router:
        router.get(SEARCH_URL).mock(return_value=httpx.Response(503))
        report, _ = run_matching(store, [MatchRequest("stalker", "Stalker", 1979)])

    assert report.failed == {"stalker"}
    assert store.film_matches(["stalker"]) == {}
