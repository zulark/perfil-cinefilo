from pathlib import Path

import httpx
import respx
from typer.testing import CliRunner

from perfil_cinefilo.catalog.wikidata import SPARQL_ENDPOINT
from perfil_cinefilo.cli.main import app
from perfil_cinefilo.settings import DEFAULT_CONFIG_PATH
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
