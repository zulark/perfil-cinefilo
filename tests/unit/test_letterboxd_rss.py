from datetime import date
from pathlib import Path

import httpx
import pytest
import respx

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.library import Mode
from perfil_cinefilo.ingest.letterboxd_rss import feed_film_slugs, parse_rss, read_rss

FEED = (Path(__file__).parents[1] / "fixtures" / "letterboxd_feed.xml").read_bytes()
FEED_URL = "https://letterboxd.com/pessoa_teste/rss/"


def expect_parse_error(feed: bytes) -> None:
    with pytest.raises(InputError) as raised:
        parse_rss(feed, "pessoa_teste")
    assert raised.value.code is ErrorCode.FEED_INVALID


def test_parses_the_feed_into_a_quick_library():
    library = parse_rss(FEED, "pessoa_teste")

    assert library.mode is Mode.QUICK
    assert library.username == "pessoa_teste"
    assert [(film.title, film.tmdb_id) for film in library.watched] == [
        ("Paris, Texas", 655),
        ("Stalker", 1398),
    ]
    assert len(library.viewings) == 3


def test_rn05_items_without_tmdb_id_are_ignored():
    library = parse_rss(FEED, "pessoa_teste")

    assert "Uma lista qualquer" not in repr(library)


def test_latest_rating_of_each_film_wins():
    ratings = {rating.film.title: rating.rating for rating in parse_rss(FEED, "pessoa_teste").ratings}

    assert ratings == {"Stalker": 5.0}


def test_rewatch_like_and_watched_date_are_read():
    library = parse_rss(FEED, "pessoa_teste")

    assert [(viewing.watched_on, viewing.rewatch) for viewing in library.viewings] == [
        (date(2026, 10, 1), False),
        (date(2026, 11, 20), True),
        (date(2026, 11, 25), False),
    ]
    assert [film.title for film in library.liked] == ["Stalker"]


def test_malformed_xml_is_feed_invalid():
    expect_parse_error(b"<rss><channel><item>")


def test_root_that_is_not_rss_is_feed_invalid():
    expect_parse_error(b"<html><body>Cloudflare</body></html>")


def test_entity_expansion_is_rejected():
    attack = b"""<?xml version="1.0"?>
<!DOCTYPE rss [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>
<rss><channel><title>&b;</title></channel></rss>"""
    expect_parse_error(attack)


@respx.mock
def test_read_rss_fetches_the_lowercase_feed_url():
    route = respx.get(FEED_URL).mock(return_value=httpx.Response(200, content=FEED))

    with httpx.Client() as client:
        library = read_rss("Pessoa_Teste", client)

    assert route.called
    assert len(library.watched) == 2


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.Response(404), ErrorCode.PROFILE_NOT_FOUND),
        (httpx.Response(503), ErrorCode.LETTERBOXD_UNAVAILABLE),
        (httpx.ConnectTimeout("timeout"), ErrorCode.LETTERBOXD_UNAVAILABLE),
    ],
)
@respx.mock
def test_read_rss_translates_http_failures(response: httpx.Response | Exception, code: ErrorCode):
    respx.get(FEED_URL).mock(side_effect=[response])

    with httpx.Client() as client, pytest.raises(InputError) as raised:
        read_rss("pessoa_teste", client)

    assert raised.value.code is code


@pytest.mark.parametrize("username", ["a", "nome com espaço", "../../etc", "x" * 16])
@respx.mock(assert_all_called=False)
def test_invalid_username_is_rejected_without_a_request(username: str):
    route = respx.get(url__startswith="https://letterboxd.com/")

    with httpx.Client() as client, pytest.raises(InputError) as raised:
        read_rss(username, client)

    assert raised.value.code is ErrorCode.USERNAME_INVALID
    assert not route.called


def test_feed_film_slugs_pairs_each_slug_with_its_tmdb_id():
    feed = (Path(__file__).parents[1] / "fixtures" / "letterboxd_feed.xml").read_bytes()

    assert feed_film_slugs(feed) == {"stalker": 1398, "paris-texas": 655}
