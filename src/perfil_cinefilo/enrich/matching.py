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
EXACT_YEAR_WEIGHT = 10
AMBIGUITY_RATIO = 3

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
    # RN-12: título igual depois de normalizado e ano a até um de distância. O peso é votos + 1,
    # multiplicado quando o ano é exato. O Letterboxd às vezes usa o ano do festival e o TMDB o do
    # lançamento: um homônimo obscuro do ano exato não pode vencer o filme famoso do ano seguinte.
    # Sem um candidato claramente mais pesado, o filme fica sem par (RN-14a)
    wanted = normalize_title(title)
    candidates: dict[int, float] = {}
    for result in results:
        release_year = _release_year(result)
        if release_year is None or abs(release_year - year) > YEAR_TOLERANCE:
            continue
        titles = {normalize_title(str(result.get(name) or "")) for name in ("title", "original_title")}
        if wanted in titles:
            weight = int(result.get("vote_count") or 0) + 1
            candidates[int(result["id"])] = weight * (EXACT_YEAR_WEIGHT if release_year == year else 1)
    ranked = sorted(candidates.items(), key=lambda item: (item[1], -item[0]), reverse=True)
    if not ranked:
        return None
    best_id, best_weight = ranked[0]
    if len(ranked) > 1 and best_weight < AMBIGUITY_RATIO * ranked[1][1]:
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
    # Sempre com o ano e sem ano, para o filme famoso de ano vizinho entrar na disputa;
    # a busca por qualquer lançamento no ano só entra se as duas primeiras não acharem nada
    if request.year is None:
        return None
    results = await tmdb.search_movies(request.title, primary_release_year=request.year)
    results += await tmdb.search_movies(request.title)
    if (tmdb_id := choose_match(results, request.title, request.year)) is not None:
        return tmdb_id
    results += await tmdb.search_movies(request.title, year=request.year)
    return choose_match(results, request.title, request.year)


def _release_year(result: Mapping[str, Any]) -> int | None:
    date = str(result.get("release_date") or "")
    return int(date[:4]) if date[:4].isdigit() else None
