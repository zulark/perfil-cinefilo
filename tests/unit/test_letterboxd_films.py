from pathlib import Path

import httpx
import pytest
import respx

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.ingest.letterboxd_films import (
    FilmListEntry,
    Throttle,
    download_film_list,
    film_list_library,
    page_path,
    parse_film_list_page,
    read_film_list,
    summary_path,
)
from perfil_cinefilo.ingest.letterboxd_rss import parse_rss
from support.letterboxd_pages import film_list_page, grid_item

FIRST_PAGE = film_list_page(
    [
        grid_item("stalker", "Stalker (1979)", rating=10, liked=True),
        grid_item("paris-texas", "Paris, Texas (1984)", rating=7),
        grid_item("o-auto-da-compadecida", "O Auto da Compadecida &amp; cia (2000)"),
    ],
    next_page=2,
)
LAST_PAGE = film_list_page([grid_item("stalker", "Stalker (1979)"), grid_item("sem-ano", "Sem Ano")])


class RecordingSleep:
    def __init__(self) -> None:
        self.waits: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def test_parse_film_list_page_reads_slug_title_year_rating_and_like():
    page = parse_film_list_page(FIRST_PAGE)

    assert page.has_next
    assert page.entries == [
        FilmListEntry("stalker", "Stalker", 1979, 5.0, True),
        FilmListEntry("paris-texas", "Paris, Texas", 1984, 3.5, False),
        FilmListEntry("o-auto-da-compadecida", "O Auto da Compadecida & cia", 2000, None, False),
    ]


def test_parse_film_list_page_without_year_or_next_page():
    page = parse_film_list_page(LAST_PAGE)

    assert not page.has_next
    assert page.entries[1] == FilmListEntry("sem-ano", "Sem Ano", None, None, False)


def test_download_pauses_between_pages_and_resumes_from_the_cache(tmp_path: Path):
    sleep = RecordingSleep()
    with respx.mock as router:
        first = router.get("https://letterboxd.com/pessoa/films/page/1/").mock(
            return_value=httpx.Response(200, text=FIRST_PAGE)
        )
        router.get("https://letterboxd.com/pessoa/films/page/2/").mock(
            return_value=httpx.Response(200, text=LAST_PAGE)
        )
        with httpx.Client() as client:
            download = download_film_list("Pessoa", tmp_path, client, Throttle(2.5, sleep), max_pages=10)
            again = download_film_list("pessoa", tmp_path, client, Throttle(2.5, sleep), max_pages=10)

    assert (download.pages, download.fetched) == (2, 2)
    assert (again.pages, again.fetched) == (2, 0)
    assert first.call_count == 1
    assert sleep.waits == [2.5]
    assert not list(tmp_path.rglob("*.part"))
    assert summary_path(tmp_path, "pessoa").is_file()
    assert [entry.slug for entry in read_film_list(tmp_path, "pessoa")] == [
        "stalker",
        "paris-texas",
        "o-auto-da-compadecida",
        "sem-ano",
    ]


def test_download_resumes_an_interrupted_profile(tmp_path: Path):
    page = page_path(tmp_path, "pessoa", 1)
    page.parent.mkdir(parents=True)
    page.write_text(FIRST_PAGE, encoding="utf-8")
    with respx.mock as router:
        router.get("https://letterboxd.com/pessoa/films/page/2/").mock(
            return_value=httpx.Response(200, text=LAST_PAGE)
        )
        with httpx.Client() as client:
            download = download_film_list("pessoa", tmp_path, client, Throttle(0), max_pages=10)

    assert (download.pages, download.fetched) == (2, 1)


@pytest.mark.parametrize(
    ("status", "code"), [(404, ErrorCode.PROFILE_NOT_FOUND), (429, ErrorCode.LETTERBOXD_UNAVAILABLE)]
)
def test_download_reports_missing_profiles_and_refusals(tmp_path: Path, status: int, code: ErrorCode):
    with respx.mock as router:
        router.get("https://letterboxd.com/pessoa/films/page/1/").mock(return_value=httpx.Response(status))
        with httpx.Client() as client, pytest.raises(InputError) as raised:
            download_film_list("pessoa", tmp_path, client, Throttle(0), max_pages=10)

    assert raised.value.code is code
    assert not page_path(tmp_path, "pessoa", 1).exists()


def test_download_rejects_invalid_usernames(tmp_path: Path):
    with httpx.Client() as client, pytest.raises(InputError) as raised:
        download_film_list("../etc", tmp_path, client, Throttle(0), max_pages=10)

    assert raised.value.code is ErrorCode.USERNAME_INVALID


def test_a_finished_list_is_read_from_its_summary_without_the_pages(tmp_path: Path):
    with respx.mock as router:
        router.get("https://letterboxd.com/pessoa/films/page/1/").mock(
            return_value=httpx.Response(200, text=LAST_PAGE)
        )
        with httpx.Client() as client:
            download_film_list("pessoa", tmp_path, client, Throttle(0), max_pages=10)
    expected = read_film_list(tmp_path, "pessoa")
    page_path(tmp_path, "pessoa", 1).unlink()

    with httpx.Client() as client:
        again = download_film_list("pessoa", tmp_path, client, Throttle(0), max_pages=10)

    assert (again.pages, again.fetched) == (1, 0)
    assert read_film_list(tmp_path, "pessoa") == expected
    assert expected[1] == FilmListEntry("sem-ano", "Sem Ano", None, None, False)


def test_film_list_library_takes_films_ratings_and_likes_from_the_list_and_dates_from_the_feed():
    feed = parse_rss((Path(__file__).parents[1] / "fixtures" / "letterboxd_feed.xml").read_bytes(), "pessoa")
    entries = [
        FilmListEntry("stalker", "Stalker", 1979, 3.0, False),
        FilmListEntry("sem-par", "Sem Par", 2001, 4.0, True),
    ]

    raw = film_list_library("pessoa", entries, {"stalker": 1398}, feed)

    assert {(film.title, film.tmdb_id) for film in raw.watched} == {
        ("Stalker", 1398),
        ("Sem Par", None),
        ("Paris, Texas", 655),
    }
    assert {(rating.film.tmdb_id, rating.rating) for rating in raw.ratings} == {(1398, 3.0), (None, 4.0)}
    assert [film.title for film in raw.liked] == ["Sem Par"]
    assert raw.viewings == feed.viewings
    assert film_list_library("pessoa", entries, {}).viewings == ()
