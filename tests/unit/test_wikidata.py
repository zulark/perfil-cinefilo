import asyncio

import httpx
import pytest
import respx

from perfil_cinefilo.catalog.wikidata import SPARQL_ENDPOINT, WikidataClient, batches
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from support.tmdb_payloads import sparql_response

ENTITY = "http://www.wikidata.org/entity/"


def facts_for(movie_ids: list[int], responses: list[httpx.Response]):
    async def run():
        async with httpx.AsyncClient() as http:
            client = WikidataClient(http, "perfil-cinefilo/teste")
            return await client.facts_for(movie_ids), client.query_count

    with respx.mock(assert_all_called=False) as router:
        route = router.post(SPARQL_ENDPOINT).mock(side_effect=responses)
        result = asyncio.run(run())
        bodies = [call.request.content.decode() for call in route.calls]
    return result, bodies


def test_collects_wikidata_id_movements_and_awards():
    films = sparql_response(
        [{"tmdb": "238", "film": f"{ENTITY}Q47703"}, {"tmdb": "655", "film": f"{ENTITY}Q160946"}]
    )
    movements = sparql_response(
        [
            {
                "tmdb": "238",
                "value": f"{ENTITY}Q1059469",
                "labelPortuguese": "Nova Hollywood",
                "labelEnglish": "New Hollywood",
            }
        ]
    )
    awards = sparql_response(
        [
            {"tmdb": "655", "value": f"{ENTITY}Q179808", "labelEnglish": "Palme d'Or"},
            {"tmdb": "655", "value": f"{ENTITY}Q179808", "labelEnglish": "Palme d'Or"},
        ]
    )

    (facts, queries), bodies = facts_for(
        [238, 655, 1], [httpx.Response(200, json=body) for body in (films, movements, awards)]
    )

    assert queries == 3
    assert facts[238].wikidata_id == "Q47703"
    assert [entity.label_portuguese for entity in facts[238].movements] == ["Nova Hollywood"]
    assert [(entity.qid, entity.label_portuguese) for entity in facts[655].awards] == [("Q179808", None)]
    assert facts[1].wikidata_id is None
    assert '"1" "238" "655"' in bodies[0].replace("+", " ").replace("%22", '"')


def test_unavailable_service_is_reported():
    with pytest.raises(InputError) as raised:
        facts_for([238], [httpx.Response(503)])

    assert raised.value.code is ErrorCode.REFERENCE_UNAVAILABLE


def test_batches_are_sorted_and_unique():
    assert batches([5, 3, 3, 1, 9], 2) == [[1, 3], [5, 9]]


def test_director_facts_keep_film_movements_with_their_widest_period():
    rows = [
        {
            "tmdb": "3776",
            "person": f"{ENTITY}Q53001",
            "value": f"{ENTITY}Q193541",
            "labelEnglish": "French New Wave",
            "start": "1958-01-01T00:00:00Z",
            "end": "1960-01-01T00:00:00Z",
        },
        {
            "tmdb": "3776",
            "person": f"{ENTITY}Q53001",
            "value": f"{ENTITY}Q193541",
            "labelEnglish": "French New Wave",
            "start": "1959-01-01T00:00:00Z",
            "end": "1962-01-01T00:00:00Z",
        },
        {"tmdb": "488", "person": f"{ENTITY}Q8877"},
    ]

    async def run():
        async with httpx.AsyncClient() as http:
            return await WikidataClient(http, "teste").director_facts([3776, 488, 1])

    with respx.mock(assert_all_called=False) as router:
        route = router.post(SPARQL_ENDPOINT).mock(
            return_value=httpx.Response(200, json=sparql_response(rows))
        )
        facts = asyncio.run(run())
        query = route.calls.last.request.content.decode()

    godard = facts[3776]
    assert godard.wikidata_id == "Q53001"
    assert [(item.entity.qid, item.start_year, item.end_year) for item in godard.movements] == [
        ("Q193541", 1958, 1962)
    ]
    assert facts[488].movements == ()
    assert facts[1].wikidata_id is None
    assert "Q3001152" in query.replace("%3A", ":")
