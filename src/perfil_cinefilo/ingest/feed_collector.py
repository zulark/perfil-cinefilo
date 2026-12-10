import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.ingest.letterboxd_rss import USERNAME_PATTERN, fetch_rss

Sleep = Callable[[float], None]


@dataclass(slots=True)
class CollectionReport:
    fetched: list[str] = field(default_factory=lambda: [])
    cached: list[str] = field(default_factory=lambda: [])
    not_found: list[str] = field(default_factory=lambda: [])
    invalid: list[str] = field(default_factory=lambda: [])
    failed: list[str] = field(default_factory=lambda: [])


def feed_path(directory: Path, username: str) -> Path:
    return directory / f"{username.lower()}.xml"


def read_usernames(path: Path) -> list[str]:
    usernames: dict[str, None] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        username = line.split("#", 1)[0].strip()
        if username:
            usernames.setdefault(username.lower(), None)
    return list(usernames)


def collect_feeds(
    usernames: Iterable[str],
    directory: Path,
    client: httpx.Client,
    delay_seconds: float,
    sleep: Sleep = time.sleep,
) -> CollectionReport:
    # Busca um perfil por vez, com pausa entre requisições, e nunca busca de novo um feed já salvo
    directory.mkdir(parents=True, exist_ok=True)
    report = CollectionReport()
    requested_before = False
    for username in usernames:
        if not USERNAME_PATTERN.fullmatch(username):
            report.invalid.append(username)
            continue
        destination = feed_path(directory, username)
        if destination.is_file():
            report.cached.append(username)
            continue
        if requested_before:
            sleep(delay_seconds)
        requested_before = True
        try:
            destination.write_bytes(fetch_rss(username, client))
        except InputError as error:
            if error.code is ErrorCode.PROFILE_NOT_FOUND:
                report.not_found.append(username)
            else:
                report.failed.append(username)
            continue
        report.fetched.append(username)
    return report
