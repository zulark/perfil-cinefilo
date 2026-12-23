import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
import respx

from perfil_cinefilo.catalog.wikidata import SPARQL_ENDPOINT
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.service.letterboxd_queue import LetterboxdQueue
from perfil_cinefilo.service.photos import people_shown
from perfil_cinefilo.service.pipeline import AnalysisPipeline, Stage
from perfil_cinefilo.settings import Settings, load_settings
from perfil_cinefilo.tmdb.client import API_BASE_URL, TmdbAuthenticationError
from support.letterboxd_pages import film_list_page, grid_item
from support.logs import listen_to_every_log
from support.tmdb_payloads import movie_payload, sparql_response

FEED = (Path(__file__).parents[1] / "fixtures" / "letterboxd_feed.xml").read_bytes()
USERNAME = "pessoa_teste"
LIST_URL = f"https://letterboxd.com/{USERNAME}/films/page/"
FEED_URL = f"https://letterboxd.com/{USERNAME}/rss/"


@pytest.fixture
def settings(isolated_environment: Path) -> Settings:
    # Sem pausas nem novas tentativas, e com um mínimo de filmes que cabe num teste
    settings = load_settings()
    return replace(
        settings,
        collector_delay_seconds=0.0,
        tmdb=replace(settings.tmdb, read_token="token", max_attempts=1),
        analysis=replace(settings.analysis, minimum_distinct_films=2),
    )


@pytest.fixture
def router() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        yield router


def mock_everything(router: respx.MockRouter) -> None:
    pages = [
        film_list_page([grid_item("stalker", "Stalker (1979)", rating=10)], next_page=2),
        film_list_page([grid_item("solaris", "Solaris (1972)"), grid_item("sumido", "Filme Sumido (1950)")]),
    ]
    for number, page in enumerate(pages, start=1):
        router.get(f"{LIST_URL}{number}/").mock(return_value=httpx.Response(200, text=page))
    router.get(FEED_URL).mock(return_value=httpx.Response(200, content=FEED))
    solaris = {"id": 593, "title": "Solaris", "release_date": "1972-03-20", "vote_count": 900}
    router.get(f"{API_BASE_URL}/search/movie").mock(
        return_value=httpx.Response(200, json={"results": [solaris]})
    )
    router.get(url__regex=rf"{API_BASE_URL}/movie/(?P<movie_id>\d+)").mock(
        side_effect=lambda request, movie_id: httpx.Response(200, json=movie_payload(int(movie_id)))
    )
    router.post(SPARQL_ENDPOINT).mock(return_value=httpx.Response(200, json=sparql_response([])))


def test_collect_goes_from_the_username_to_the_library_and_tells_each_stage(
    settings: Settings, router: respx.MockRouter
):
    mock_everything(router)
    progress: list[tuple[Stage, int, int | None]] = []

    with AnalysisPipeline(settings) as pipeline:
        collected = pipeline.collect("Pessoa_Teste", on_progress=lambda *step: progress.append(step))

    assert collected.library.username == USERNAME
    assert {1398, 593} <= set(collected.library.films)
    assert collected.library.ratings[1398] == 5.0
    assert collected.library.unmatched_count == 1
    assert collected.library.viewings
    assert not collected.reference_failed
    assert list(dict.fromkeys(stage for stage, _, _ in progress)) == [
        Stage.FILMS,
        Stage.MATCHING,
        Stage.DETAILS,
    ]
    assert (Stage.FILMS, 2, None) in progress
    # RN-14b: o par de Stalker vem do RSS, então só os outros dois são buscados
    assert (Stage.MATCHING, 2, 2) in progress


def test_a_second_analysis_reuses_the_saved_list_and_the_catalog(
    settings: Settings, router: respx.MockRouter
):
    mock_everything(router)
    with AnalysisPipeline(settings) as pipeline:
        first = pipeline.collect(USERNAME)
        already_requested = len(router.calls)
        second = pipeline.collect(USERNAME)

    assert second == first
    assert [str(call.request.url) for call in list(router.calls)[already_requested:]] == [FEED_URL]


def test_rn05_a_missing_feed_does_not_stop_the_analysis(settings: Settings, router: respx.MockRouter):
    mock_everything(router)
    router.get(FEED_URL).mock(return_value=httpx.Response(503))
    router.get(f"{API_BASE_URL}/search/movie").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {"id": 593, "title": "Solaris", "release_date": "1972-03-20", "vote_count": 900},
                    {"id": 1398, "title": "Stalker", "release_date": "1979-05-25", "vote_count": 2100},
                ]
            },
        )
    )

    with AnalysisPipeline(settings) as pipeline:
        library = pipeline.collect(USERNAME).library

    assert set(library.films) == {593, 1398}
    assert library.viewings == ()


@pytest.mark.parametrize(
    ("status", "expected"),
    [(404, ErrorCode.PROFILE_NOT_FOUND), (503, ErrorCode.LETTERBOXD_UNAVAILABLE)],
)
def test_failure_reading_the_list(
    settings: Settings, router: respx.MockRouter, status: int, expected: ErrorCode
):
    router.get(f"{LIST_URL}1/").mock(return_value=httpx.Response(status))

    with AnalysisPipeline(settings) as pipeline, pytest.raises(InputError) as raised:
        pipeline.collect(USERNAME)

    assert raised.value.code is expected


def test_failure_while_matching(settings: Settings, router: respx.MockRouter):
    mock_everything(router)
    router.get(f"{API_BASE_URL}/search/movie").mock(return_value=httpx.Response(401))

    with AnalysisPipeline(settings) as pipeline, pytest.raises(TmdbAuthenticationError):
        pipeline.collect(USERNAME)


def test_too_few_films_because_the_catalog_is_down_is_not_blamed_on_the_list(
    settings: Settings, router: respx.MockRouter
):
    mock_everything(router)
    router.get(url__regex=rf"{API_BASE_URL}/movie/(?P<movie_id>\d+)").mock(return_value=httpx.Response(503))

    with AnalysisPipeline(settings) as pipeline, pytest.raises(InputError) as raised:
        pipeline.collect(USERNAME)

    assert raised.value.code is ErrorCode.CATALOG_UNAVAILABLE


def test_rn06_a_short_list_says_how_many_films_were_recognized(settings: Settings, router: respx.MockRouter):
    mock_everything(router)
    settings = replace(settings, analysis=replace(settings.analysis, minimum_distinct_films=50))

    with AnalysisPipeline(settings) as pipeline, pytest.raises(InputError) as raised:
        pipeline.collect(USERNAME)

    assert raised.value.code is ErrorCode.TOO_FEW_FILMS
    assert raised.value.details["minimum"] == 50


def test_without_the_token_nothing_is_requested(settings: Settings, router: respx.MockRouter):
    settings = replace(settings, tmdb=replace(settings.tmdb, read_token=None))

    with AnalysisPipeline(settings) as pipeline, pytest.raises(TmdbAuthenticationError):
        pipeline.collect(USERNAME)

    assert not router.calls


@pytest.mark.parametrize("username", ["..", ".", "../rss", "a/b", "com espaço"])
def test_an_invalid_username_touches_neither_the_disk_nor_the_network(
    settings: Settings, router: respx.MockRouter, username: str
):
    kept = settings.samples_directory / "films" / "outra_pessoa" / "films.json"
    kept.parent.mkdir(parents=True)
    kept.write_text("{}", encoding="utf-8")

    with AnalysisPipeline(settings) as pipeline, pytest.raises(InputError) as raised:
        pipeline.collect(username, refresh=True)

    assert raised.value.code is ErrorCode.USERNAME_INVALID
    assert kept.is_file()
    assert not router.calls


def test_refresh_replaces_the_saved_list(settings: Settings, router: respx.MockRouter):
    mock_everything(router)
    with AnalysisPipeline(settings) as pipeline:
        pipeline.download_list(USERNAME)
        router.get(f"{LIST_URL}1/").mock(
            return_value=httpx.Response(200, text=film_list_page([grid_item("ordet", "Ordet (1955)")]))
        )
        untouched = pipeline.download_list(USERNAME)
        refreshed = pipeline.download_list(USERNAME, refresh=True)

    saved = (pipeline.films_directory / USERNAME / "films.json").read_text(encoding="utf-8")
    assert (untouched.fetched, refreshed.fetched) == (0, 1)
    assert "ordet" in saved and "stalker" not in saved


def test_a_refresh_that_fails_halfway_keeps_the_saved_list(settings: Settings, router: respx.MockRouter):
    mock_everything(router)
    with AnalysisPipeline(settings) as pipeline:
        pipeline.download_list(USERNAME)
        summary = pipeline.films_directory / USERNAME / "films.json"
        before = summary.read_bytes()
        router.get(f"{LIST_URL}2/").mock(return_value=httpx.Response(503))

        with pytest.raises(InputError):
            pipeline.download_list(USERNAME, refresh=True)

    assert summary.read_bytes() == before


def test_analyze_ends_in_the_portrait_with_the_photos_of_who_appears(
    settings: Settings, router: respx.MockRouter
):
    mock_everything(router)
    people = router.get(url__regex=rf"{API_BASE_URL}/person/(?P<person_id>\d+)").mock(
        side_effect=lambda request, person_id: httpx.Response(200, json={"profile_path": f"/{person_id}.jpg"})
    )
    stages: list[Stage] = []

    with AnalysisPipeline(settings) as pipeline:
        analysis = pipeline.analyze(USERNAME, on_progress=lambda stage, *_: stages.append(stage))
        requested = people.call_count
        again = pipeline.analyze(USERNAME)

    shown = people_shown(analysis.profile.portrait)
    assert stages[-1] is Stage.READING
    assert analysis.profile.portrait.username == USERNAME
    assert shown and dict(analysis.photos) == {person_id: f"/{person_id}.jpg" for person_id in shown}
    assert again.photos == analysis.photos
    assert people.call_count == requested == len(shown)


def test_the_analysis_ends_even_if_every_photo_fails(settings: Settings, router: respx.MockRouter):
    mock_everything(router)
    router.get(url__startswith=f"{API_BASE_URL}/person/").mock(return_value=httpx.Response(503))

    with AnalysisPipeline(settings) as pipeline:
        analysis = pipeline.analyze(USERNAME)

    assert analysis.profile.portrait.film_count >= 2
    assert dict(analysis.photos) == {}


def test_a_broken_photo_lookup_never_fails_the_analysis(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    listen_to_every_log(caplog, monkeypatch)

    async def explode(*_: object) -> dict[int, str | None]:
        raise OSError("disco cheio")

    monkeypatch.setattr("perfil_cinefilo.service.pipeline.load_photos", explode)

    with AnalysisPipeline(settings) as pipeline:
        assert pipeline.photos([1, 2]) == {}

    assert "OSError" in caplog.text


def test_simultaneous_analyses_write_to_the_same_catalog(settings: Settings, router: respx.MockRouter):
    mock_everything(router)
    people = [f"pessoa_{number}" for number in range(4)]
    for number, person in enumerate(people):
        films = [grid_item(f"filme-{number}-{index}", f"Solaris {index} (1972)") for index in range(30)]
        router.get(f"https://letterboxd.com/{person}/films/page/1/").mock(
            return_value=httpx.Response(200, text=film_list_page(films))
        )
        router.get(f"https://letterboxd.com/{person}/rss/").mock(
            return_value=httpx.Response(200, content=FEED)
        )

    with AnalysisPipeline(settings) as pipeline, ThreadPoolExecutor(len(people)) as threads:
        collected = list(threads.map(pipeline.collect, people))

    assert [item.library.username for item in collected] == people
    assert all(item.library.unmatched_count == 30 for item in collected)


class FakeLetterboxd(httpx.BaseTransport):
    # Relógio de mentira: cada resposta leva um segundo, e a pausa só anda o relógio
    def __init__(self) -> None:
        self.now = 100.0
        self.in_progress = 0
        self.periods: list[tuple[float, float]] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.in_progress += 1
        assert self.in_progress == 1, "duas requisições ao mesmo tempo"
        started_at = self.now
        self.now += 1.0
        self.periods.append((started_at, self.now))
        self.in_progress -= 1
        return httpx.Response(200, text="ok")

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_the_pause_between_letterboxd_requests_holds_across_simultaneous_analyses():
    letterboxd = FakeLetterboxd()
    queue = LetterboxdQueue(2.5, letterboxd, clock=lambda: letterboxd.now, sleep=letterboxd.sleep)

    def read_pages() -> None:
        for page in range(1, 5):
            assert client.get(f"https://letterboxd.com/alguem/films/page/{page}/").text == "ok"

    with httpx.Client(transport=queue) as client:
        threads = [threading.Thread(target=read_pages) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    pauses = [
        later[0] - earlier[1]
        for earlier, later in zip(letterboxd.periods, letterboxd.periods[1:], strict=False)
    ]
    assert len(letterboxd.periods) == 12
    assert pauses == [2.5] * 11


def test_the_feed_waits_in_the_same_queue_as_the_pages(settings: Settings, router: respx.MockRouter):
    mock_everything(router)
    pauses: list[float] = []
    with AnalysisPipeline(replace(settings, collector_delay_seconds=2.5)) as pipeline:
        queue = LetterboxdQueue(2.5, clock=lambda: 0.0, sleep=pauses.append)
        pipeline.letterboxd = httpx.Client(transport=queue)
        pipeline.collect(USERNAME)

    # Duas páginas e o RSS: a primeira sai na hora, as outras duas esperam
    assert pauses == [2.5, 2.5]
