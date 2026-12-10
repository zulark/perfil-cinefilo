import asyncio
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from perfil_cinefilo.catalog.store import CatalogStore
from perfil_cinefilo.domain.errors import InputError
from perfil_cinefilo.tmdb.client import TmdbAuthenticationError, TmdbClient

YEAR_TOLERANCE = 1
AMBIGUITY_VOTE_RATIO = 3

Clock = Callable[[], datetime]
Progress = Callable[[int, int], None]


@dataclass(frozen=True, slots=True)
class MatchRequest:
    slug: str
    title: str
    year: int | None


@dataclass(frozen=True, slots=True)
class MatchReport:
    matched: dict[str, int]
    unmatched: frozenset[str]
    failed: frozenset[str]
    searched: int


def normalize_title(title: str) -> str:
    # RN-11: minúsculas, sem acentos nem pontuação, espaços colapsados; "&" vale "and"
    decomposed = unicodedata.normalize("NFKD", title.casefold().replace("&", " and "))
    plain = "".join(character for character in decomposed if not unicodedata.combining(character))
    return " ".join(re.sub(r"[^\w\s]", " ", plain).split())


def choose_match(results: Iterable[Mapping[str, Any]], title: str, year: int) -> int | None:
    # RN-12: título igual depois de normalizado e ano a até um de distância; o ano exato vence.
    # Dois homônimos do mesmo ano sem um claramente mais votado ficam sem par (RN-14): errar o filme é pior
    wanted = normalize_title(title)
    candidates: dict[int, tuple[bool, int]] = {}
    for result in results:
        release_year = _release_year(result)
        if release_year is None or abs(release_year - year) > YEAR_TOLERANCE:
            continue
        titles = {normalize_title(str(result.get(name) or "")) for name in ("title", "original_title")}
        if wanted in titles:
            candidates[int(result["id"])] = (release_year == year, int(result.get("vote_count") or 0))
    ranked = sorted(candidates.items(), key=lambda item: (item[1], -item[0]), reverse=True)
    if not ranked:
        return None
    (best_id, (best_exact, best_votes)), rivals = ranked[0], ranked[1:]
    if rivals:
        rival_exact, rival_votes = rivals[0][1]
        if rival_exact == best_exact and best_votes < AMBIGUITY_VOTE_RATIO * max(rival_votes, 1):
            return None
    return best_id


async def match_films(
    requests: Iterable[MatchRequest],
    store: CatalogStore,
    tmdb: TmdbClient,
    concurrency: int,
    clock: Clock = lambda: datetime.now(UTC),
    on_progress: Progress | None = None,
) -> MatchReport:
    # RN-13: cada filme é buscado uma vez só; o resultado, com ou sem par, fica no catálogo
    wanted = {request.slug: request for request in requests}
    known = store.film_matches(wanted)
    pending = [wanted[slug] for slug in sorted(wanted) if slug not in known]
    semaphore = asyncio.Semaphore(concurrency)
    failed: set[str] = set()
    done = 0

    async def search(request: MatchRequest) -> None:
        nonlocal done
        async with semaphore:
            try:
                tmdb_id = await _search(request, tmdb)
            except InputError:
                failed.add(request.slug)
                return
        store.save_film_match(request.slug, tmdb_id, clock())
        known[request.slug] = tmdb_id
        done += 1
        if on_progress is not None:
            on_progress(done, len(pending))

    try:
        async with asyncio.TaskGroup() as group:
            for request in pending:
                group.create_task(search(request))
    except* TmdbAuthenticationError as errors:
        raise errors.exceptions[0] from None

    matched = {slug: tmdb_id for slug, tmdb_id in known.items() if tmdb_id is not None}
    return MatchReport(
        matched=matched,
        unmatched=frozenset(slug for slug in known if slug not in matched),
        failed=frozenset(failed),
        searched=len(pending) - len(failed),
    )


async def _search(request: MatchRequest, tmdb: TmdbClient) -> int | None:
    # Primeiro o ano de lançamento exato, depois qualquer lançamento no ano, por fim sem ano
    if request.year is None:
        return None
    for filters in ({"primary_release_year": request.year}, {"year": request.year}, {}):
        results = await tmdb.search_movies(request.title, **filters)
        if (tmdb_id := choose_match(results, request.title, request.year)) is not None:
            return tmdb_id
    return None


def _release_year(result: Mapping[str, Any]) -> int | None:
    date = str(result.get("release_date") or "")
    return int(date[:4]) if date[:4].isdigit() else None
