import asyncio
from datetime import UTC, datetime

import httpx
import pytest
import respx

from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.domain.film import Gender, Person
from perfil_cinefilo.domain.portrait import Credits, Places, Portrait
from perfil_cinefilo.domain.portrait import PersonPresence as Presence
from perfil_cinefilo.service.photos import load_photos, people_shown
from perfil_cinefilo.tmdb.client import API_BASE_URL, TmdbClient
from perfil_cinefilo.tmdb.rate_limiter import RateLimiter

NOW = datetime(2026, 12, 23, tzinfo=UTC)


def photos_of(
    person_ids: list[int], store: CatalogStore, timeout_seconds: float = 5
) -> dict[int, str | None]:
    async def run():
        async with httpx.AsyncClient() as http:
            client = TmdbClient(http, "token", RateLimiter(1000), max_attempts=1)
            return await load_photos(person_ids, store, client, 4, timeout_seconds, clock=lambda: NOW)

    return asyncio.run(run())


def person_route(router: respx.MockRouter, person_id: int, response: httpx.Response) -> respx.Route:
    return router.get(f"{API_BASE_URL}/person/{person_id}").mock(return_value=response)


def presence(person_id: int) -> Presence:
    return Presence(Person(person_id, f"Pessoa {person_id}", Gender.UNKNOWN), film_count=3, films=())


def test_only_the_people_shown_in_the_portrait_are_looked_up():
    portrait = Portrait(
        username=None,
        film_count=0,
        total_minutes=0,
        temperaments=(),
        traits=(),
        conflict=None,
        absent=None,
        directors=(presence(1), presence(2)),
        timeline=None,
        places=Places(country_count=0, countries=()),
        credits=Credits(
            director=presence(1), writer=None, cinematographer=presence(3), composer=None, cast=(presence(4),)
        ),
        habits=(),
        fingerprint="abc",
    )

    assert people_shown(portrait) == {1, 2, 3, 4}


@respx.mock
def test_photos_are_fetched_once_and_a_person_without_photo_is_remembered(respx_mock: respx.MockRouter):
    store = CatalogStore.in_memory()
    with_photo = person_route(respx_mock, 1, httpx.Response(200, json={"id": 1, "profile_path": "/um.jpg"}))
    without_photo = person_route(respx_mock, 2, httpx.Response(200, json={"id": 2, "profile_path": None}))
    unknown = person_route(respx_mock, 3, httpx.Response(404))

    first = photos_of([1, 2, 3], store)
    second = photos_of([1, 2, 3], store)

    assert first == second == {1: "/um.jpg", 2: None, 3: None}
    assert [with_photo.call_count, without_photo.call_count, unknown.call_count] == [1, 1, 1]


@pytest.mark.parametrize(
    "failure", [httpx.Response(503), httpx.Response(401), httpx.Response(200, text="isto não é json")]
)
def test_a_failed_photo_is_left_out_and_tried_again_later(failure: httpx.Response):
    store = CatalogStore.in_memory()
    with respx.mock as router:
        person_route(router, 1, httpx.Response(200, json={"id": 1, "profile_path": "/um.jpg"}))
        person_route(router, 2, failure)
        photos = photos_of([1, 2], store)

    assert photos == {1: "/um.jpg"}
    assert store.person_photos([1, 2]) == {1: "/um.jpg"}


def test_slow_photos_do_not_hold_the_profile():
    store = CatalogStore.in_memory()

    async def never_answers(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(60)
        return httpx.Response(200)

    with respx.mock as router:
        person_route(router, 1, httpx.Response(200, json={"id": 1, "profile_path": "/um.jpg"}))
        router.get(f"{API_BASE_URL}/person/2").mock(side_effect=never_answers)
        photos = photos_of([1, 2], store, timeout_seconds=2)

    assert photos == {1: "/um.jpg"}
