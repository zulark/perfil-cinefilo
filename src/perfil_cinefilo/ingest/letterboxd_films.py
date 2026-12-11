import json
import re
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from http import HTTPStatus
from pathlib import Path
from typing import Any, cast

import httpx

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.library import FilmReference, RawLibrary, RawRating, is_valid_rating
from perfil_cinefilo.ingest.letterboxd_rss import USERNAME_PATTERN

FILMS_URL = "https://letterboxd.com/{username}/films/page/{page}/"
DISPLAY_NAME_PATTERN = re.compile(r"(?P<title>.+) \((?P<year>\d{4})\)")
RATING_CLASS_PATTERN = re.compile(r"rated-(\d{1,2})")
SUMMARY_FILE = "films.json"

Sleep = Callable[[float], None]
PageProgress = Callable[[int], None]


@dataclass(frozen=True, slots=True)
class FilmListEntry:
    slug: str
    title: str
    year: int | None
    rating: float | None
    liked: bool


@dataclass(slots=True)
class FilmListPage:
    entries: list[FilmListEntry] = field(default_factory=lambda: [])
    has_next: bool = False


@dataclass(frozen=True, slots=True)
class FilmListDownload:
    pages: int
    fetched: int


class Throttle:
    # Pausa antes de cada requisição, menos a primeira, valendo para todos os perfis da rodada
    def __init__(self, delay_seconds: float, sleep: Sleep = time.sleep) -> None:
        self._delay_seconds = delay_seconds
        self._sleep = sleep
        self._requested_before = False

    def wait(self) -> None:
        if self._requested_before:
            self._sleep(self._delay_seconds)
        self._requested_before = True


class _FilmGridParser(HTMLParser):
    # Cada filme é um "li.griditem": slug e nome com ano no pôster, nota e curtida logo abaixo
    def __init__(self) -> None:
        super().__init__()
        self.page = FilmListPage()
        self._inside_item = False
        self._slug: str | None = None
        self._display_name = ""
        self._rating: float | None = None
        self._liked = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "li" and "griditem" in classes:
            self._inside_item = True
            self._slug, self._display_name, self._rating, self._liked = None, "", None, False
        elif tag == "a" and "next" in classes:
            self.page.has_next = True
        elif not self._inside_item:
            return
        elif slug := attributes.get("data-item-slug"):
            self._slug = slug
            self._display_name = (
                attributes.get("data-item-full-display-name") or attributes.get("data-item-name") or ""
            )
        elif tag == "span" and "rating" in classes:
            self._rating = _rating_from_classes(classes)
        elif tag == "span" and "icon-liked" in classes:
            self._liked = True

    def handle_endtag(self, tag: str) -> None:
        if tag != "li" or not self._inside_item:
            return
        self._inside_item = False
        if self._slug:
            title, year = _split_display_name(self._display_name)
            self.page.entries.append(FilmListEntry(self._slug, title, year, self._rating, self._liked))


def parse_film_list_page(html: str) -> FilmListPage:
    parser = _FilmGridParser()
    parser.feed(html)
    parser.close()
    return parser.page


def page_path(directory: Path, username: str, page_number: int) -> Path:
    return directory / username.lower() / f"page-{page_number:03d}.html"


def summary_path(directory: Path, username: str) -> Path:
    return directory / username.lower() / SUMMARY_FILE


def download_film_list(
    username: str,
    directory: Path,
    client: httpx.Client,
    throttle: Throttle,
    max_pages: int,
    on_page: PageProgress | None = None,
) -> FilmListDownload:
    # Página já salva não é baixada de novo, então uma rodada interrompida continua de onde parou
    # Quando a lista termina, o resumo guarda os filmes já lidos: as próximas rodadas nem abrem o HTML
    if not USERNAME_PATTERN.fullmatch(username):
        raise InputError(ErrorCode.USERNAME_INVALID)
    summary = summary_path(directory, username)
    if summary.is_file():
        return FilmListDownload(_read_summary(summary)[0], 0)
    fetched = 0
    entries: dict[str, FilmListEntry] = {}
    for page_number in range(1, max_pages + 1):
        path = page_path(directory, username, page_number)
        if path.is_file():
            html = path.read_text(encoding="utf-8")
        else:
            throttle.wait()
            html = _fetch_page(username, page_number, client)
            _write_atomically(path, html)
            fetched += 1
        page = parse_film_list_page(html)
        for entry in page.entries:
            entries.setdefault(entry.slug, entry)
        if on_page is not None:
            on_page(page_number)
        if not page.has_next:
            _write_summary(summary, page_number, list(entries.values()))
            return FilmListDownload(page_number, fetched)
    _write_summary(summary, max_pages, list(entries.values()))
    return FilmListDownload(max_pages, fetched)


def read_film_list(directory: Path, username: str) -> list[FilmListEntry]:
    summary = summary_path(directory, username)
    if summary.is_file():
        return _read_summary(summary)[1]
    entries: dict[str, FilmListEntry] = {}
    for path in sorted((directory / username.lower()).glob("page-*.html")):
        for entry in parse_film_list_page(path.read_text(encoding="utf-8")).entries:
            entries.setdefault(entry.slug, entry)
    return list(entries.values())


def forget_film_list(directory: Path, username: str) -> None:
    # Para baixar de novo uma lista que mudou desde a última vez
    shutil.rmtree(directory / username.lower(), ignore_errors=True)


def film_list_library(
    username: str,
    entries: Sequence[FilmListEntry],
    matches: Mapping[str, int],
    feed: RawLibrary | None = None,
) -> RawLibrary:
    # A lista dá todos os filmes, a nota atual e a curtida; o RSS acrescenta datas e revisões.
    # Filme do RSS que ainda não está na lista salva também entra, com a nota e a curtida do RSS
    references = {
        entry.slug: FilmReference(entry.title, entry.year, f"/film/{entry.slug}/", matches.get(entry.slug))
        for entry in entries
    }
    watched = list(references.values())
    ratings = [
        RawRating(references[entry.slug], entry.rating) for entry in entries if entry.rating is not None
    ]
    liked = [references[entry.slug] for entry in entries if entry.liked]
    if feed is not None:
        listed = {reference.tmdb_id for reference in watched if reference.tmdb_id is not None}
        watched += [film for film in feed.watched if film.tmdb_id not in listed]
        ratings += [rating for rating in feed.ratings if rating.film.tmdb_id not in listed]
        liked += [film for film in feed.liked if film.tmdb_id not in listed]
    return RawLibrary(
        username=username,
        watched=tuple(sorted(watched, key=FilmReference.sort_key)),
        ratings=tuple(sorted(ratings, key=lambda rating: rating.film.sort_key())),
        viewings=feed.viewings if feed is not None else (),
        reviews=(),
        watchlist=(),
        liked=tuple(sorted(liked, key=FilmReference.sort_key)),
        favorites=(),
        unresolved_favorites=0,
    )


def _fetch_page(username: str, page_number: int, client: httpx.Client) -> str:
    try:
        response = client.get(
            FILMS_URL.format(username=username.lower(), page=page_number), follow_redirects=True
        )
    except httpx.HTTPError as error:
        raise InputError(ErrorCode.LETTERBOXD_UNAVAILABLE) from error
    if response.status_code == HTTPStatus.NOT_FOUND:
        raise InputError(ErrorCode.PROFILE_NOT_FOUND)
    if response.status_code != HTTPStatus.OK:
        raise InputError(ErrorCode.LETTERBOXD_UNAVAILABLE)
    return response.text


def _write_summary(path: Path, pages: int, entries: list[FilmListEntry]) -> None:
    rows = [[entry.slug, entry.title, entry.year, entry.rating, entry.liked] for entry in entries]
    _write_atomically(path, json.dumps({"pages": pages, "entries": rows}, ensure_ascii=False))


def _read_summary(path: Path) -> tuple[int, list[FilmListEntry]]:
    data = cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
    rows = cast(list[list[Any]], data["entries"])
    return int(data["pages"]), [
        FilmListEntry(str(slug), str(title), year, rating, bool(liked))
        for slug, title, year, rating, liked in rows
    ]


def _write_atomically(path: Path, text: str) -> None:
    # Um Ctrl+C no meio da escrita não pode deixar uma página pela metade no cache
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".part")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _split_display_name(display_name: str) -> tuple[str, int | None]:
    match = DISPLAY_NAME_PATTERN.fullmatch(display_name.strip())
    if match is None:
        return display_name.strip(), None
    return match.group("title"), int(match.group("year"))


def _rating_from_classes(classes: list[str]) -> float | None:
    for name in classes:
        if match := RATING_CLASS_PATTERN.fullmatch(name):
            rating = int(match.group(1)) / 2
            return rating if is_valid_rating(rating) else None
    return None
