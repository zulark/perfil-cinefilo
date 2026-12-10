import time
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from http import HTTPStatus

import httpx

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.ingest.letterboxd_rss import USERNAME_PATTERN

FOLLOWERS_URL = "https://letterboxd.com/{username}/followers/page/{page}/"

Sleep = Callable[[float], None]


@dataclass(frozen=True, slots=True)
class Member:
    username: str
    watched_count: int


@dataclass(slots=True)
class MemberPage:
    members: list[Member] = field(default_factory=lambda: [])
    has_next: bool = False


class _MemberTableParser(HTMLParser):
    # Lê a tabela de membros: o nome vem do link "name" e o total de filmes da coluna "col-watched"
    def __init__(self) -> None:
        super().__init__()
        self.page = MemberPage()
        self._username: str | None = None
        self._cell: str | None = None
        self._reading_watched = False
        self._watched_text = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "td":
            self._cell = (
                "member" if "col-member" in classes else "watched" if "col-watched" in classes else None
            )
        elif tag == "a" and self._cell == "member" and "name" in classes:
            self._username = (attributes.get("href") or "").strip("/") or None
        elif tag == "a" and self._cell == "watched":
            self._reading_watched = True
            self._watched_text = ""
        elif tag == "a" and "next" in classes:
            self.page.has_next = True

    def handle_data(self, data: str) -> None:
        if self._reading_watched:
            self._watched_text += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._reading_watched:
            self._reading_watched = False
            digits = "".join(character for character in self._watched_text if character.isdigit())
            if self._username and USERNAME_PATTERN.fullmatch(self._username):
                self.page.members.append(Member(self._username.lower(), int(digits or 0)))
            self._username = None
        elif tag == "td":
            self._cell = None


def parse_member_page(html: str) -> MemberPage:
    parser = _MemberTableParser()
    parser.feed(html)
    parser.close()
    return parser.page


def fetch_followers(
    username: str,
    client: httpx.Client,
    max_pages: int,
    delay_seconds: float,
    sleep: Sleep = time.sleep,
) -> list[Member]:
    # Uma página por vez, com a mesma pausa do coletor de feeds
    if not USERNAME_PATTERN.fullmatch(username):
        raise InputError(ErrorCode.USERNAME_INVALID)
    members: dict[str, Member] = {}
    for page_number in range(1, max_pages + 1):
        if page_number > 1:
            sleep(delay_seconds)
        try:
            response = client.get(
                FOLLOWERS_URL.format(username=username.lower(), page=page_number), follow_redirects=True
            )
        except httpx.HTTPError as error:
            raise InputError(ErrorCode.LETTERBOXD_UNAVAILABLE) from error
        if response.status_code == HTTPStatus.NOT_FOUND:
            raise InputError(ErrorCode.PROFILE_NOT_FOUND)
        if response.status_code != HTTPStatus.OK:
            raise InputError(ErrorCode.LETTERBOXD_UNAVAILABLE)
        page = parse_member_page(response.text)
        for member in page.members:
            members.setdefault(member.username, member)
        if not page.has_next:
            break
    return list(members.values())
