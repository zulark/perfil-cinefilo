import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from typer.testing import CliRunner, Result

from perfil_cinefilo.catalog.store import WikidataFacts
from perfil_cinefilo.catalog.wikidata import SPARQL_ENDPOINT
from perfil_cinefilo.cli.main import app
from perfil_cinefilo.settings import DEFAULT_CONFIG_PATH
from support.contract import contract_differences, contract_example
from support.letterboxd_export_builder import sample_archive
from support.tmdb_payloads import movie_payload, sparql_response

runner = CliRunner()
FEED = (Path(__file__).parents[1] / "fixtures" / "letterboxd_feed.xml").read_bytes()


def write_sample(tmp_path: Path) -> Path:
    path = tmp_path / "export.zip"
    path.write_bytes(sample_archive())
    return path


def test_inspect_export_prints_a_portuguese_summary(tmp_path: Path):
    result = runner.invoke(app, ["inspect-export", str(write_sample(tmp_path))])

    assert result.exit_code == 0, result.output
    assert "Filmes vistos: 6" in result.output
    assert "Favoritos reconhecidos: 2 de 3" in result.output
    assert "Diário de 05/01/2024 a 01/06/2025" in result.output
    assert "★★★★★" in result.output


def test_inspect_export_prints_an_english_summary(tmp_path: Path):
    result = runner.invoke(app, ["inspect-export", str(write_sample(tmp_path)), "--locale", "en"])

    assert result.exit_code == 0, result.output
    assert "Films watched: 6" in result.output
    assert "Diary entries: 5 (2 rewatches)" in result.output


def test_inspect_export_reports_a_missing_file(tmp_path: Path):
    result = runner.invoke(app, ["inspect-export", str(tmp_path / "nada.zip")])

    assert result.exit_code == 1
    assert "Arquivo não encontrado" in result.output


def test_inspect_export_reports_a_corrupted_file(tmp_path: Path):
    path = tmp_path / "quebrado.zip"
    path.write_bytes(b"isto nao e um zip")

    result = runner.invoke(app, ["inspect-export", str(path)])

    assert result.exit_code == 1
    assert "Não deu pra abrir esse .zip" in result.output


@respx.mock
def test_inspect_rss_prints_a_summary():
    respx.get("https://letterboxd.com/pessoa_teste/rss/").mock(return_value=httpx.Response(200, content=FEED))

    result = runner.invoke(app, ["inspect-rss", "pessoa_teste"])

    assert result.exit_code == 0, result.output
    assert "Filmes vistos: 2" in result.output
    assert "Registros no diário: 3 (1 revisões)" in result.output


@respx.mock
def test_inspect_rss_reports_a_missing_profile():
    respx.get("https://letterboxd.com/ninguem/rss/").mock(return_value=httpx.Response(404))

    result = runner.invoke(app, ["inspect-rss", "ninguem", "--locale", "en"])

    assert result.exit_code == 1
    assert "We couldn't find that profile" in result.output


def prepare_exploration(data_directory: Path, monkeypatch, token: str | None) -> None:
    if token:
        monkeypatch.setenv("TMDB_READ_TOKEN", token)
    feeds = data_directory / "samples" / "rss"
    feeds.mkdir(parents=True)
    (feeds / "pessoa_teste.xml").write_bytes(FEED)


def test_explore_rss_requires_the_tmdb_token(isolated_environment: Path, monkeypatch):
    prepare_exploration(isolated_environment, monkeypatch, token=None)

    result = runner.invoke(app, ["explore-rss", "pessoa_teste"])

    assert result.exit_code == 1
    assert "Falta o token do TMDB" in result.output


@respx.mock
def test_explore_rss_uses_the_saved_feed_and_caches_the_catalog(isolated_environment: Path, monkeypatch):
    prepare_exploration(isolated_environment, monkeypatch, token="token")
    tmdb = respx.get(url__regex=r"https://api\.themoviedb\.org/3/movie/(?P<movie_id>\d+)").mock(
        side_effect=lambda request, movie_id: httpx.Response(200, json=movie_payload(int(movie_id)))
    )
    respx.post(SPARQL_ENDPOINT).mock(return_value=httpx.Response(200, json=sparql_response([])))

    first = runner.invoke(app, ["explore-rss", "pessoa_teste"])
    second = runner.invoke(app, ["explore-rss", "pessoa_teste", "--locale", "en"])

    assert first.exit_code == 0, first.output
    assert "Filmes no catálogo: 2 de 2" in first.output
    assert "2 requisições ao TMDB" in first.output
    assert "Ficção científica" in first.output
    assert "Andrei Tarkovsky" in first.output
    assert second.exit_code == 0, second.output
    assert "0 TMDB requests" in second.output
    assert tmdb.call_count == 2


@respx.mock
def test_explore_rss_reports_a_rejected_token(isolated_environment: Path, monkeypatch):
    prepare_exploration(isolated_environment, monkeypatch, token="token-vencido")
    respx.get(url__startswith="https://api.themoviedb.org/3/movie/").mock(return_value=httpx.Response(401))

    result = runner.invoke(app, ["explore-rss", "pessoa_teste", "--skip-wikidata"])

    assert result.exit_code == 1
    assert "O TMDB recusou o token" in result.output


def test_collect_rss_reads_the_list_and_saves_feeds(isolated_environment: Path, monkeypatch):
    # Sem a pausa real entre requisições
    config = isolated_environment.parent / "settings.toml"
    config.write_text(
        DEFAULT_CONFIG_PATH.read_text(encoding="utf-8").replace("delay_seconds = 2.5", "delay_seconds = 0"),
        encoding="utf-8",
    )
    monkeypatch.setenv("PERFIL_CINEFILO_CONFIG", str(config))
    usernames = isolated_environment / "samples" / "usernames.txt"
    usernames.parent.mkdir(parents=True)
    usernames.write_text("pessoa_teste\nsumiu\n", encoding="utf-8")

    with respx.mock(assert_all_called=False) as router:
        router.get("https://letterboxd.com/pessoa_teste/rss/").mock(
            return_value=httpx.Response(200, content=FEED)
        )
        router.get("https://letterboxd.com/sumiu/rss/").mock(return_value=httpx.Response(404))
        result = runner.invoke(app, ["collect-rss"])

    assert result.exit_code == 0, result.output
    assert "Baixados: 1" in result.output
    assert "sumiu" in result.output
    assert (isolated_environment / "samples" / "rss" / "pessoa_teste.xml").read_bytes() == FEED


def test_collect_rss_without_the_list_fails():
    result = runner.invoke(app, ["collect-rss"])

    assert result.exit_code == 1


def test_collect_followers_appends_active_members(isolated_environment: Path):
    page = (Path(__file__).parents[1] / "fixtures" / "letterboxd_followers_page.html").read_text(
        encoding="utf-8"
    )
    last_page = page.replace('<a class="next" href="/alguem/followers/page/2/">Next</a>', "")

    with respx.mock(assert_all_called=False) as router:
        router.get("https://letterboxd.com/alguem/followers/page/1/").mock(
            return_value=httpx.Response(200, text=last_page)
        )
        result = runner.invoke(app, ["collect-followers", "alguem", "--min-films", "100"])

    usernames = (isolated_environment / "samples" / "usernames.txt").read_text(encoding="utf-8")
    assert result.exit_code == 0, result.output
    assert "Seguidores lidos: 2" in result.output
    assert "pessoa_um" in usernames
    assert "pessoa_dois" not in usernames


@respx.mock
def test_enrich_samples_loads_the_films_of_every_saved_feed(isolated_environment: Path, monkeypatch):
    prepare_exploration(isolated_environment, monkeypatch, token="token")
    (isolated_environment / "samples" / "rss" / "quebrado.xml").write_bytes(b"<html>")
    tmdb = respx.get(url__regex=r"https://api\.themoviedb\.org/3/movie/(?P<movie_id>\d+)").mock(
        side_effect=lambda request, movie_id: httpx.Response(200, json=movie_payload(int(movie_id)))
    )

    result = runner.invoke(app, ["enrich-samples", "--skip-wikidata"])

    assert result.exit_code == 0, result.output
    assert "Feeds lidos: 2" in result.output
    assert "2 de 2" in result.output
    assert tmdb.call_count == 2


FILMS_PER_PROFILE = 60


def save_sample_profiles(data_directory: Path, profiles: int) -> None:
    # Perfis sintéticos com lista de filmes, RSS e catálogo locais: nenhuma requisição é necessária
    from datetime import UTC, datetime

    from perfil_cinefilo.catalog.store import CatalogStore
    from perfil_cinefilo.catalog.tmdb_payload import film_from_payload
    from support.letterboxd_pages import film_list_page, grid_item

    checked_at = datetime(2026, 12, 10, tzinfo=UTC)
    samples = data_directory / "samples"
    (samples / "rss").mkdir(parents=True, exist_ok=True)
    store = CatalogStore.open(data_directory / "catalog.sqlite")
    names = []
    for profile in range(profiles):
        name = f"perfil_{profile}"
        names.append(name)
        items = []
        for index in range(FILMS_PER_PROFILE):
            movie_id = profile * 100 + index + 1
            year = 1950 + profile * 5 + index % 12
            film = film_from_payload(movie_payload(movie_id, release_date=f"{year}-01-01"))
            assert film is not None
            store.save_film(film, checked_at)
            store.save_wikidata({movie_id: WikidataFacts(None, (), ())}, checked_at)
            store.save_film_match(f"filme-{movie_id}", movie_id, checked_at)
            items.append(grid_item(f"filme-{movie_id}", f"Filme {movie_id} ({year})"))
        page = samples / "films" / name / "page-001.html"
        page.parent.mkdir(parents=True)
        page.write_text(film_list_page(items), encoding="utf-8")
        (samples / "rss" / f"{name}.xml").write_text(
            '<rss xmlns:letterboxd="https://letterboxd.com" xmlns:tmdb="https://themoviedb.org"><channel>'
            "</channel></rss>",
            encoding="utf-8",
        )
    (samples / "usernames.txt").write_text("\n".join([*names, "sem_lista"]) + "\n", encoding="utf-8")
    store.close()


def test_calibrate_writes_the_same_population_twice_without_network(isolated_environment: Path):
    save_sample_profiles(isolated_environment, profiles=5)
    population_file = isolated_environment / "population" / "population.json"

    with respx.mock:
        first = runner.invoke(app, ["calibrate"])
        written = population_file.read_bytes()
        second = runner.invoke(app, ["calibrate"])

    assert first.exit_code == 0, first.output
    assert "Perfis usados: 5 de 5 com lista de filmes" in first.output
    assert "Máquina do tempo: 5" in first.output
    assert second.exit_code == 0
    assert population_file.read_bytes() == written
    assert b"perfil_" not in written


def test_axes_reads_the_population_and_names_the_poles(isolated_environment: Path, monkeypatch):
    save_sample_profiles(isolated_environment, profiles=5)
    monkeypatch.setenv("TMDB_READ_TOKEN", "token")
    with respx.mock:
        runner.invoke(app, ["calibrate"])
        result = runner.invoke(app, ["axes", "perfil_0"])
        english = runner.invoke(app, ["axes", "perfil_4", "--locale", "en"])

    assert result.exit_code == 0, result.output
    assert "Máquina do tempo: 1956" in result.output
    assert "Alma de Cinemateca" in result.output
    assert "Do contra: sem valor (amostra de 0, mínimo 20)" in result.output
    assert "Opening Night Regular" in english.output


def test_axes_refuses_profiles_with_too_few_films(isolated_environment: Path, monkeypatch):
    from support.letterboxd_pages import film_list_page, grid_item

    prepare_exploration(isolated_environment, monkeypatch, token="token")
    page = isolated_environment / "samples" / "films" / "pessoa_teste" / "page-001.html"
    page.parent.mkdir(parents=True)
    page.write_text(
        film_list_page(
            [grid_item("stalker", "Stalker (1979)"), grid_item("paris-texas", "Paris, Texas (1984)")]
        ),
        encoding="utf-8",
    )
    with respx.mock as router:
        router.get(url__regex=r"https://api\.themoviedb\.org/3/movie/(?P<movie_id>\d+)").mock(
            side_effect=lambda request, movie_id: httpx.Response(200, json=movie_payload(int(movie_id)))
        )
        result = runner.invoke(app, ["axes", "pessoa_teste"])

    assert result.exit_code == 1
    assert "Só 2 filmes reconhecidos" in result.output


def analyze_sample(
    isolated_environment: Path, monkeypatch, *arguments: str, calibrated: bool = True
) -> Result:
    # Amostra toda local; só os serviços externos que a análise ainda procura são simulados
    save_sample_profiles(isolated_environment, profiles=5)
    monkeypatch.setenv("TMDB_READ_TOKEN", "token")
    with respx.mock(assert_all_called=False) as router:
        router.post(SPARQL_ENDPOINT).mock(return_value=httpx.Response(200, json=sparql_response([])))
        router.get(url__regex=r"https://api\.themoviedb\.org/3/person/(?P<person_id>\d+)").mock(
            side_effect=lambda request, person_id: httpx.Response(
                200, json={"id": int(person_id), "profile_path": f"/pessoa-{person_id}.jpg"}
            )
        )
        if calibrated:
            runner.invoke(app, ["calibrate"])
        result = runner.invoke(app, ["analyze", "perfil_0", *arguments])
    assert result.exit_code == 0, result.output
    return result


@pytest.mark.parametrize(("locale", "findings_title"), [("pt-BR", "Observações"), ("en", "Findings")])
def test_analyze_prints_the_portrait_and_the_findings(
    isolated_environment: Path, monkeypatch, locale: str, findings_title: str
):
    # Cinco perfis de mentira quase iguais não surpreendem ninguém; sem população vale a surpresa provisória
    output = analyze_sample(isolated_environment, monkeypatch, "--locale", locale, calibrated=False).output
    portrait_text, _, findings = output.partition(f"\n{findings_title}\n")

    # Persona, tagline, pelo menos um parágrafo de leitura e o veredito
    assert len([line for line in portrait_text.splitlines() if line]) >= 4
    assert findings.startswith("• ")
    assert "*" not in output


def test_analyze_explains_temperaments_traits_and_every_candidate(isolated_environment: Path, monkeypatch):
    output = analyze_sample(isolated_environment, monkeypatch, "--explain").output

    assert "Temperamentos (altura no radar · fatia · filmes)" in output
    assert "Traços na frente (filmes · fatia · força)" in output
    assert "Todas as observações candidatas" in output


@pytest.mark.parametrize("locale", ["pt-BR", "en"])
def test_analyze_json_prints_only_the_contract(isolated_environment: Path, monkeypatch, locale: str):
    result = analyze_sample(isolated_environment, monkeypatch, "--json", "--locale", locale)
    profile = json.loads(result.stdout)

    assert contract_differences(profile, contract_example()) == []
    assert profile["locale"] == locale
    assert profile["username"] == "perfil_0"
    assert profile["credits"]["director"]["photo_path"] == "/pessoa-100.jpg"


def test_serve_only_listens_on_this_machine_and_keeps_paths_out_of_the_log(monkeypatch):
    calls: list[dict[str, Any]] = []
    monkeypatch.setenv("TMDB_READ_TOKEN", "token")
    monkeypatch.setattr("uvicorn.run", lambda app, **options: calls.append(options))

    default = runner.invoke(app, ["serve"])
    chosen = runner.invoke(app, ["serve", "--host", "0.0.0.0", "--port", "9000", "--locale", "en"])

    assert default.exit_code == 0, default.output
    assert "http://127.0.0.1:8000" in default.output
    assert chosen.exit_code == 0, chosen.output
    assert [(call["host"], call["port"]) for call in calls] == [("127.0.0.1", 8000), ("0.0.0.0", 9000)]
    assert all(call["access_log"] is False for call in calls)


def test_serve_requires_the_tmdb_token(monkeypatch):
    monkeypatch.setattr("uvicorn.run", lambda *_, **__: pytest.fail("não devia subir"))

    result = runner.invoke(app, ["serve"])

    assert result.exit_code == 1
    assert "Falta o token do TMDB" in result.output


def test_collect_films_downloads_matches_and_enriches(isolated_environment: Path, monkeypatch):
    from support.letterboxd_pages import film_list_page, grid_item

    samples = isolated_environment / "samples"
    (samples / "rss").mkdir(parents=True)
    (samples / "rss" / "pessoa_teste.xml").write_bytes(FEED)
    (samples / "usernames.txt").write_text("pessoa_teste\n", encoding="utf-8")
    monkeypatch.setenv("TMDB_READ_TOKEN", "token")
    page = film_list_page(
        [grid_item("stalker", "Stalker (1979)", rating=8), grid_item("solaris", "Solaris (1972)")]
    )
    with respx.mock(assert_all_called=False) as router:
        router.get("https://letterboxd.com/pessoa_teste/films/page/1/").mock(
            return_value=httpx.Response(200, text=page)
        )
        search = router.get("https://api.themoviedb.org/3/search/movie").mock(
            return_value=httpx.Response(
                200,
                json={
                    "results": [
                        {"id": 593, "title": "Solaris", "release_date": "1972-03-20", "vote_count": 900}
                    ]
                },
            )
        )
        for movie_id in (1398, 593):
            router.get(f"https://api.themoviedb.org/3/movie/{movie_id}").mock(
                return_value=httpx.Response(200, json=movie_payload(movie_id))
            )
        router.post(SPARQL_ENDPOINT).mock(return_value=httpx.Response(200, json=sparql_response([])))
        result = runner.invoke(app, ["collect-films"])
        again = runner.invoke(app, ["collect-films"])

    assert result.exit_code == 0, result.output
    assert "[1/1] pessoa_teste: 1 páginas (1 baixadas agora)" in result.output
    assert "Reconhecidos: 2 de 2 · Buscas nesta execução: 1" in result.output
    assert "Filmes no catálogo: 2 de 2" in result.output
    assert search.call_count == 2
    assert again.exit_code == 0, again.output
    assert "(0 baixadas agora)" in again.output
    assert "Buscas nesta execução: 0" in again.output
