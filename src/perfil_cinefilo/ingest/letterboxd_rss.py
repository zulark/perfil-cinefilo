import re
from http import HTTPStatus
from xml.etree.ElementTree import Element, ParseError

import httpx
from defusedxml.ElementTree import fromstring

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.library import (
    FilmReference,
    Mode,
    RawLibrary,
    RawRating,
    RawViewing,
)
from perfil_cinefilo.ingest.parsing import parse_date, parse_rating

RSS_URL = "https://letterboxd.com/{username}/rss/"
FILM_LINK_PATTERN = re.compile(r"/film/([^/]+)/")
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]{2,15}")
LETTERBOXD_NAMESPACE_HINT = "letterboxd"
TMDB_NAMESPACE_HINT = "themoviedb"


def read_rss(username: str, client: httpx.Client) -> RawLibrary:
    return parse_rss(fetch_rss(username, client), username)


def fetch_rss(username: str, client: httpx.Client) -> bytes:
    if not USERNAME_PATTERN.fullmatch(username):
        raise InputError(ErrorCode.USERNAME_INVALID)
    try:
        response = client.get(RSS_URL.format(username=username.lower()), follow_redirects=True)
    except httpx.HTTPError as error:
        raise InputError(ErrorCode.LETTERBOXD_UNAVAILABLE) from error
    if response.status_code == HTTPStatus.NOT_FOUND:
        raise InputError(ErrorCode.PROFILE_NOT_FOUND)
    if response.status_code != HTTPStatus.OK:
        raise InputError(ErrorCode.LETTERBOXD_UNAVAILABLE)
    return response.content


def parse_rss(feed: bytes, username: str) -> RawLibrary:
    channel = _channel(feed)

    viewings: list[RawViewing] = []
    liked: dict[int, FilmReference] = {}
    for item in channel.iter("item"):
        viewing = _viewing_from_item(item)
        if viewing is None:
            continue
        viewings.append(viewing)
        if _child_text(item, LETTERBOXD_NAMESPACE_HINT, "memberLike").casefold() == "yes":
            liked[_tmdb_id(viewing.film)] = viewing.film

    viewings.sort(key=RawViewing.sort_key)
    films = {_tmdb_id(viewing.film): viewing.film for viewing in viewings}
    latest_ratings: dict[int, RawRating] = {}
    for viewing in viewings:
        if viewing.rating is not None:
            latest_ratings[_tmdb_id(viewing.film)] = RawRating(film=viewing.film, rating=viewing.rating)

    return RawLibrary(
        mode=Mode.QUICK,
        username=username,
        watched=tuple(sorted(films.values(), key=FilmReference.sort_key)),
        ratings=tuple(sorted(latest_ratings.values(), key=lambda rating: rating.film.sort_key())),
        viewings=tuple(viewings),
        reviews=(),
        watchlist=(),
        liked=tuple(sorted(liked.values(), key=FilmReference.sort_key)),
        favorites=(),
        unresolved_favorites=0,
    )


def feed_film_slugs(feed: bytes) -> dict[str, int]:
    # O link de cada item traz o slug do filme, e o item traz o id do TMDB: é um par já confirmado
    slugs: dict[str, int] = {}
    for item in _channel(feed).iter("item"):
        tmdb_id = _child_text(item, TMDB_NAMESPACE_HINT, "movieId")
        link = FILM_LINK_PATTERN.search(item.findtext("link") or "")
        if tmdb_id.isdigit() and link:
            slugs[link.group(1)] = int(tmdb_id)
    return slugs


def _channel(feed: bytes) -> Element:
    try:
        root = fromstring(feed)
    except (ParseError, ValueError) as error:
        raise InputError(ErrorCode.FEED_INVALID) from error
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise InputError(ErrorCode.FEED_INVALID)
    return channel


def _viewing_from_item(item: Element) -> RawViewing | None:
    # RN-05: item sem id do TMDB (lista, por exemplo) fica de fora
    tmdb_id = _child_text(item, TMDB_NAMESPACE_HINT, "movieId")
    title = _child_text(item, LETTERBOXD_NAMESPACE_HINT, "filmTitle")
    if not tmdb_id.isdigit() or not title:
        return None
    year = _child_text(item, LETTERBOXD_NAMESPACE_HINT, "filmYear")
    film = FilmReference(title=title, year=int(year) if year.isdigit() else None, tmdb_id=int(tmdb_id))
    return RawViewing(
        film=film,
        watched_on=parse_date(_child_text(item, LETTERBOXD_NAMESPACE_HINT, "watchedDate")),
        rating=parse_rating(_child_text(item, LETTERBOXD_NAMESPACE_HINT, "memberRating")),
        rewatch=_child_text(item, LETTERBOXD_NAMESPACE_HINT, "rewatch").casefold() == "yes",
    )


def _child_text(item: Element, namespace_hint: str, local_name: str) -> str:
    # Compara pelo nome local e por um trecho do namespace, para não depender da URI exata
    for child in item:
        namespace, _, name = child.tag.rpartition("}")
        if name == local_name and namespace_hint in namespace:
            return (child.text or "").strip()
    return ""


def _tmdb_id(film: FilmReference) -> int:
    assert film.tmdb_id is not None
    return film.tmdb_id
