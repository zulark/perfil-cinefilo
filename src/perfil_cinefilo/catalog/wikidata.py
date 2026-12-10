from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from http import HTTPStatus
from typing import Any

import httpx

from perfil_cinefilo.catalog.store import WikidataFacts
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.film import WikidataEntity

SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"
TMDB_MOVIE_PROPERTY = "P4947"
MOVEMENT_PROPERTY = "P135"
AWARD_PROPERTY = "P166"
ENTITY_PREFIX = "http://www.wikidata.org/entity/"

FILMS_QUERY = """
SELECT ?tmdb ?film WHERE {{
  VALUES ?tmdb {{ {values} }}
  ?film wdt:{tmdb_property} ?tmdb .
}}
"""

LINKED_QUERY = """
SELECT ?tmdb ?value ?labelPortuguese ?labelEnglish WHERE {{
  VALUES ?tmdb {{ {values} }}
  ?film wdt:{tmdb_property} ?tmdb ;
        wdt:{property} ?value .
  OPTIONAL {{ ?value rdfs:label ?labelBrazil . FILTER(LANG(?labelBrazil) = "pt-br") }}
  OPTIONAL {{ ?value rdfs:label ?labelPortugal . FILTER(LANG(?labelPortugal) = "pt") }}
  OPTIONAL {{ ?value rdfs:label ?labelEnglish . FILTER(LANG(?labelEnglish) = "en") }}
  BIND(COALESCE(?labelBrazil, ?labelPortugal) AS ?labelPortuguese)
}}
"""

Binding = Mapping[str, Mapping[str, str]]


class WikidataClient:
    def __init__(self, http: httpx.AsyncClient, user_agent: str) -> None:
        self._http = http
        self._headers = {"Accept": "application/sparql-results+json", "User-Agent": user_agent}
        self.query_count = 0

    async def facts_for(self, movie_ids: Sequence[int]) -> dict[int, WikidataFacts]:
        values = " ".join(f'"{movie_id}"' for movie_id in sorted(set(movie_ids)))
        films = await self._select(FILMS_QUERY.format(values=values, tmdb_property=TMDB_MOVIE_PROPERTY))
        movements = await self._linked(values, MOVEMENT_PROPERTY)
        awards = await self._linked(values, AWARD_PROPERTY)

        identifiers: dict[int, str] = {}
        for binding in films:
            identifiers.setdefault(int(binding["tmdb"]["value"]), _qid(binding["film"]["value"]))
        return {
            movie_id: WikidataFacts(
                wikidata_id=identifiers.get(movie_id),
                movements=tuple(movements.get(movie_id, ())),
                awards=tuple(awards.get(movie_id, ())),
            )
            for movie_id in movie_ids
        }

    async def _linked(self, values: str, property_id: str) -> dict[int, list[WikidataEntity]]:
        bindings = await self._select(
            LINKED_QUERY.format(values=values, tmdb_property=TMDB_MOVIE_PROPERTY, property=property_id)
        )
        linked: defaultdict[int, dict[str, WikidataEntity]] = defaultdict(dict)
        for binding in bindings:
            entity = WikidataEntity(
                qid=_qid(binding["value"]["value"]),
                label_portuguese=_optional_value(binding, "labelPortuguese"),
                label_english=_optional_value(binding, "labelEnglish"),
            )
            linked[int(binding["tmdb"]["value"])].setdefault(entity.qid, entity)
        return {
            movie_id: sorted(entities.values(), key=lambda entity: entity.qid)
            for movie_id, entities in linked.items()
        }

    async def _select(self, query: str) -> list[Binding]:
        self.query_count += 1
        try:
            response = await self._http.post(SPARQL_ENDPOINT, data={"query": query}, headers=self._headers)
        except httpx.HTTPError as error:
            raise InputError(ErrorCode.REFERENCE_UNAVAILABLE) from error
        if response.status_code != HTTPStatus.OK:
            raise InputError(ErrorCode.REFERENCE_UNAVAILABLE)
        payload: dict[str, Any] = response.json()
        bindings: list[Binding] = payload["results"]["bindings"]
        return bindings


def batches(movie_ids: Iterable[int], size: int) -> list[list[int]]:
    ordered = sorted(set(movie_ids))
    return [ordered[start : start + size] for start in range(0, len(ordered), size)]


def _qid(uri: str) -> str:
    return uri.removeprefix(ENTITY_PREFIX)


def _optional_value(binding: Binding, name: str) -> str | None:
    cell = binding.get(name)
    return cell["value"] if cell else None
