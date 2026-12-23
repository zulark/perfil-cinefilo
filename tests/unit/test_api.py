import asyncio
import json
import threading
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI

from perfil_cinefilo.api.app import create_app
from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.service.jobs import Analyze
from perfil_cinefilo.service.pipeline import Stage
from perfil_cinefilo.settings import Settings, load_settings
from support.letterboxd_pages import film_list_page, grid_item
from support.logs import listen_to_every_log

WAIT_SECONDS = 10.0
Client = httpx.AsyncClient


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    settings = load_settings()
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<title>Lettergraph</title>", encoding="utf-8")
    (web / "app.js").write_text("export const ready = true", encoding="utf-8")
    return replace(settings, web_directory=web)


def fake_analysis(username: str, refresh: bool, on_progress: Callable[..., None]):
    on_progress(Stage.READING, 0, None)
    return {
        locale: {"locale": locale.value, "username": username, "coverage": {"matched": 60}}
        for locale in Locale
    }


class BlockedAnalysis:
    def __init__(self) -> None:
        self.release = threading.Event()
        self.count = 0

    def __call__(self, username: str, refresh: bool, on_progress: Callable[..., None]):
        self.count += 1
        on_progress(Stage.MATCHING, 40, 120)
        assert self.release.wait(WAIT_SECONDS)
        return fake_analysis(username, refresh, on_progress)


def call(
    settings: Settings, scenario: Callable[[Client], Awaitable[Any]], analyze: Analyze = fake_analysis
) -> Any:
    return call_app(create_app(settings, analyze), scenario)


def call_app(app: FastAPI, scenario: Callable[[Client], Awaitable[Any]]) -> Any:
    async def run() -> Any:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            # Se uma análise travar o event loop, o teste falha em vez de ficar parado
            return await asyncio.wait_for(scenario(client), WAIT_SECONDS)

    return asyncio.run(run())


async def finished(client: Client, identifier: str, locale: str | None = None) -> dict[str, Any]:
    params = {"locale": locale} if locale else {}
    while True:
        body = (await client.get(f"/api/analyses/{identifier}", params=params)).json()
        if body["status"] != "running":
            return body
        await asyncio.sleep(0.005)


def test_an_analysis_goes_from_running_to_done(settings: Settings):
    analysis = BlockedAnalysis()

    async def scenario(client: Client):
        started = await client.post("/api/analyses", json={"username": "Pessoa_Teste"})
        running = started.json()
        while running["stage"] != "matching":
            running = (await client.get(started.headers["Location"])).json()
        analysis.release.set()
        return started, running, await finished(client, running["id"])

    started, running, done = call(settings, scenario, analysis)

    assert started.status_code == 202
    assert running == {
        "id": running["id"],
        "username": "pessoa_teste",
        "status": "running",
        "stage": "matching",
        "progress": {"done": 40, "total": 120},
        "profile": None,
        "error": None,
    }
    assert done["status"] == "done"
    assert done["profile"]["locale"] == "pt-BR"
    assert done["error"] is None


def test_the_event_loop_stays_free_while_an_analysis_runs(settings: Settings):
    analysis = BlockedAnalysis()

    async def scenario(client: Client):
        started = await client.post("/api/analyses", json={"username": "pessoa_teste"})
        answers = await asyncio.gather(
            client.get("/api/health"), client.get(started.headers["Location"]), client.get("/")
        )
        still_running = (await client.get(started.headers["Location"])).json()["status"]
        analysis.release.set()
        return answers, still_running

    answers, still_running = call(settings, scenario, analysis)

    assert [answer.status_code for answer in answers] == [200, 200, 200]
    assert still_running == "running"


def test_two_requests_for_the_same_person_share_one_analysis(settings: Settings):
    analysis = BlockedAnalysis()

    async def scenario(client: Client):
        answers = await asyncio.gather(
            client.post("/api/analyses", json={"username": "pessoa_teste"}),
            client.post("/api/analyses", json={"username": "PESSOA_TESTE"}),
        )
        analysis.release.set()
        await finished(client, answers[0].json()["id"])
        return [answer.json()["id"] for answer in answers]

    first, second = call(settings, scenario, analysis)

    assert first == second
    assert analysis.count == 1


def test_rn67_changing_the_locale_does_not_analyze_again(settings: Settings):
    calls: list[str] = []

    def analyze(username: str, refresh: bool, on_progress: Callable[..., None]):
        calls.append(username)
        return fake_analysis(username, refresh, on_progress)

    async def scenario(client: Client):
        started = await client.post("/api/analyses", json={"username": "pessoa_teste", "locale": "en"})
        identifier = started.json()["id"]
        chosen = await finished(client, identifier)
        return chosen, await finished(client, identifier, "pt-BR"), await finished(client, identifier, "en")

    chosen, portuguese, english = call(settings, scenario, analyze)

    assert chosen["profile"]["locale"] == "en"
    assert portuguese["profile"]["locale"] == "pt-BR"
    assert english["profile"]["locale"] == "en"
    assert calls == ["pessoa_teste"]


def test_a_failed_analysis_brings_the_code_and_the_message_in_the_chosen_language(settings: Settings):
    def analyze(username: str, refresh: bool, on_progress: Callable[..., None]):
        raise InputError(ErrorCode.TOO_FEW_FILMS, count=12, minimum=50)

    async def scenario(client: Client):
        started = await client.post("/api/analyses", json={"username": "pessoa_teste"})
        identifier = started.json()["id"]
        return await finished(client, identifier), await finished(client, identifier, "en")

    portuguese, english = call(settings, scenario, analyze)

    assert portuguese["status"] == "failed"
    assert portuguese["profile"] is None
    assert portuguese["error"] == {
        "code": "too_few_films",
        "message": "Só 12 filmes reconhecidos; a análise precisa de pelo menos 50.",
    }
    assert english["error"]["message"].startswith("Only 12 films recognized")


def assert_problem(response: httpx.Response, status: int, code: str) -> dict[str, Any]:
    body = response.json()
    assert response.status_code == status
    assert response.headers["Content-Type"] == "application/problem+json"
    assert body["status"] == status
    assert body["code"] == code
    assert body["detail"]
    return body


def test_an_invalid_username_is_refused_in_the_requested_language(settings: Settings):
    async def scenario(client: Client):
        return [
            await client.post("/api/analyses", json={"username": "../segredo", "locale": "en"}),
            await client.post(
                "/api/analyses", json={"username": "a" * 500}, headers={"Accept-Language": "pt-BR,pt;q=0.9"}
            ),
        ]

    english, portuguese = call(settings, scenario)

    assert "doesn't look like" in assert_problem(english, 422, "username_invalid")["detail"]
    assert "Esse não parece" in assert_problem(portuguese, 422, "username_invalid")["detail"]
    assert "segredo" not in english.text


def test_too_many_analyses_is_a_clear_error(settings: Settings):
    analysis = BlockedAnalysis()
    limited = replace(settings, api=replace(settings.api, max_simultaneous_analyses=1))

    async def scenario(client: Client):
        await client.post("/api/analyses", json={"username": "pessoa_um"})
        refused = await client.post("/api/analyses", json={"username": "pessoa_dois"})
        analysis.release.set()
        return refused

    refused = call(limited, scenario, analysis)

    assert_problem(refused, 429, "too_many_analyses")
    assert int(refused.headers["Retry-After"]) > 0


def test_every_other_error_is_also_a_problem(settings: Settings):
    async def scenario(client: Client):
        return [
            await client.get("/api/analyses/nao-existe"),
            await client.get("/api/nada"),
            await client.get("/nada.html"),
            await client.post("/api/analyses", json={"nome": "pessoa_teste"}),
            await client.post("/api/analyses", content=b"{quebrado"),
            await client.delete("/api/analyses"),
        ]

    unknown_job, unknown_route, unknown_file, incomplete, broken, wrong_method = call(settings, scenario)

    assert_problem(unknown_job, 404, "analysis_not_found")
    assert_problem(unknown_route, 404, "page_not_found")
    assert_problem(unknown_file, 404, "page_not_found")
    assert_problem(incomplete, 422, "request_invalid")
    assert_problem(broken, 422, "request_invalid")
    assert_problem(wrong_method, 405, "request_invalid")
    assert "pessoa_teste" not in incomplete.text


def test_an_unexpected_error_in_a_request_does_not_leak(
    settings: Settings, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
):
    listen_to_every_log(caplog, monkeypatch)
    app = create_app(settings, fake_analysis)
    routes = app.router.routes

    @app.get("/api/broken")
    async def broken() -> None:
        raise RuntimeError("segredo no meio da mensagem")

    # A rota nova precisa vir antes dos arquivos estáticos, que respondem por todo o resto
    routes.insert(0, routes.pop())

    async def scenario(client: Client):
        return await client.get("/api/broken")

    response = call_app(app, scenario)

    assert_problem(response, 500, "internal_error")
    assert "segredo" not in response.text + caplog.text
    assert "RuntimeError" in caplog.text


def test_health_reports_versions_and_the_catalog_size(settings: Settings):
    async def scenario(client: Client):
        return (await client.get("/api/health")).json()

    health = call(settings, scenario)

    assert health["status"] == "ok"
    assert health["versions"].keys() == {"engine", "population", "texts"}
    assert health["catalog"] == {"films": 0}


def test_the_front_is_served_with_the_security_headers(settings: Settings):
    async def scenario(client: Client):
        return [
            await client.get("/"),
            await client.get("/app.js"),
            await client.get("/api/health"),
            await client.get("/nada.html"),
        ]

    responses = call(settings, scenario)
    page, script, health, _ = responses

    assert "Lettergraph" in page.text
    assert script.headers["Content-Type"].startswith("text/javascript")
    for response in responses:
        policy = dict(
            directive.split(" ", 1) for directive in response.headers["Content-Security-Policy"].split("; ")
        )
        assert policy["default-src"] == "'self'"
        assert policy["img-src"] == "'self' https://image.tmdb.org blob: data:"
        assert policy["connect-src"] == "'self' https://image.tmdb.org"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert page.headers["Cache-Control"] == "no-cache"
    assert health.headers["Cache-Control"] == "no-store"


def test_the_app_starts_without_the_front(settings: Settings, tmp_path: Path):
    async def scenario(client: Client):
        return await client.get("/"), await client.get("/api/health")

    front, health = call(replace(settings, web_directory=tmp_path / "vazio"), scenario)

    assert_problem(front, 404, "page_not_found")
    assert health.status_code == 200


def test_rn83_logs_of_a_real_collection_never_name_the_person_or_the_films(
    settings: Settings, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
):
    listen_to_every_log(caplog, monkeypatch)
    settings = replace(
        settings,
        collector_delay_seconds=0.0,
        tmdb=replace(settings.tmdb, read_token="token", max_attempts=1),
    )

    async def scenario(client: Client):
        started = await client.post("/api/analyses", json={"username": "pessoa_teste"})
        body = await finished(client, started.json()["id"])
        await client.get("/pessoa_teste")
        return body

    # Pipeline de verdade: a lista chega, o casamento busca o título e a análise para por poucos filmes
    with respx.mock(assert_all_called=False) as router:
        router.get("https://letterboxd.com/pessoa_teste/films/page/1/").mock(
            return_value=httpx.Response(200, text=film_list_page([grid_item("stalker", "Stalker (1979)")]))
        )
        router.get("https://letterboxd.com/pessoa_teste/rss/").mock(return_value=httpx.Response(404))
        search = router.get("https://api.themoviedb.org/3/search/movie").mock(
            return_value=httpx.Response(200, json={"results": []})
        )
        body = call_app(create_app(settings), scenario)

    assert body["error"]["code"] == "too_few_films"
    assert search.called
    assert "result=too_few_films" in caplog.text
    assert "stages=films:" in caplog.text
    assert "POST /api/analyses 202" in caplog.text
    assert "GET static 404" in caplog.text
    for secret in ("pessoa_teste", "stalker", "Stalker", "token"):
        assert secret not in caplog.text


def test_the_contract_example_travels_whole(settings: Settings):
    example = json.loads(
        (Path(__file__).parents[1] / "fixtures" / "profile_example.json").read_text(encoding="utf-8")
    )

    async def scenario(client: Client):
        started = await client.post("/api/analyses", json={"username": "exemplo"})
        return await finished(client, started.json()["id"])

    body = call(settings, scenario, lambda *_: {locale: example for locale in Locale})

    assert body["profile"] == example
