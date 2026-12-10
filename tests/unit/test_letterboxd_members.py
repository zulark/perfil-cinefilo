from pathlib import Path

import httpx
import pytest
import respx

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.ingest.feed_collector import append_usernames, read_usernames
from perfil_cinefilo.ingest.letterboxd_members import Member, fetch_followers, parse_member_page

PAGE = (Path(__file__).parents[1] / "fixtures" / "letterboxd_followers_page.html").read_text(encoding="utf-8")
LAST_PAGE = PAGE.replace('<a class="next" href="/alguem/followers/page/2/">Next</a>', "").replace(
    "pessoa_um", "pessoa_tres"
)


def test_parses_usernames_and_watched_counts():
    page = parse_member_page(PAGE)

    assert page.members == [Member("pessoa_um", 2521), Member("pessoa_dois", 87)]
    assert page.has_next


def test_follows_pages_with_a_pause_until_the_last_one():
    waits: list[float] = []
    with respx.mock(assert_all_called=False) as router:
        router.get("https://letterboxd.com/alguem/followers/page/1/").mock(
            return_value=httpx.Response(200, text=PAGE)
        )
        router.get("https://letterboxd.com/alguem/followers/page/2/").mock(
            return_value=httpx.Response(200, text=LAST_PAGE)
        )
        third = router.get("https://letterboxd.com/alguem/followers/page/3/")
        with httpx.Client() as client:
            members = fetch_followers("Alguem", client, max_pages=5, delay_seconds=2.5, sleep=waits.append)

    assert [member.username for member in members] == ["pessoa_um", "pessoa_dois", "pessoa_tres"]
    assert waits == [2.5]
    assert not third.called


def test_stops_at_the_page_limit():
    with respx.mock(assert_all_called=False) as router:
        route = router.get(url__startswith="https://letterboxd.com/alguem/followers/").mock(
            return_value=httpx.Response(200, text=PAGE)
        )
        with httpx.Client() as client:
            fetch_followers("alguem", client, max_pages=2, delay_seconds=0, sleep=lambda _: None)

    assert route.call_count == 2


def test_missing_profile_and_invalid_username():
    with respx.mock(assert_all_called=False) as router:
        router.get(url__startswith="https://letterboxd.com/").mock(return_value=httpx.Response(404))
        with httpx.Client() as client, pytest.raises(InputError) as raised:
            fetch_followers("sumiu", client, max_pages=1, delay_seconds=0)
        assert raised.value.code is ErrorCode.PROFILE_NOT_FOUND

        with httpx.Client() as client, pytest.raises(InputError) as raised:
            fetch_followers("../etc", client, max_pages=1, delay_seconds=0)
        assert raised.value.code is ErrorCode.USERNAME_INVALID


def test_append_usernames_adds_only_new_names_under_a_header(tmp_path: Path):
    path = tmp_path / "usernames.txt"
    path.write_text("ja_tem\n", encoding="utf-8")

    added = append_usernames(path, ["Ja_Tem", "nova", "nova", "outra"], "seguidores de alguem")

    assert added == ["nova", "outra"]
    assert read_usernames(path) == ["ja_tem", "nova", "outra"]
    assert "# seguidores de alguem" in path.read_text(encoding="utf-8")
    assert append_usernames(path, ["nova"], "de novo") == []
