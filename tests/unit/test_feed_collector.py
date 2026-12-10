from pathlib import Path

import httpx
import respx

from perfil_cinefilo.ingest.feed_collector import collect_feeds, feed_path, read_usernames

FEED = (Path(__file__).parents[1] / "fixtures" / "letterboxd_feed.xml").read_bytes()


def test_read_usernames_ignores_comments_blank_lines_and_duplicates(tmp_path: Path):
    path = tmp_path / "usernames.txt"
    path.write_text("# críticos\nAlguem\n\nalguem  # repetido\noutra_pessoa\n", encoding="utf-8")

    assert read_usernames(path) == ["alguem", "outra_pessoa"]


@respx.mock(assert_all_called=False)
def test_collects_with_a_pause_between_requests_and_skips_saved_feeds(
    tmp_path: Path, respx_mock: respx.Router
):
    feed_path(tmp_path, "ja_salvo").write_bytes(FEED)
    respx_mock.get("https://letterboxd.com/primeira/rss/").mock(
        return_value=httpx.Response(200, content=FEED)
    )
    respx_mock.get("https://letterboxd.com/segunda/rss/").mock(return_value=httpx.Response(200, content=FEED))
    respx_mock.get("https://letterboxd.com/sumiu/rss/").mock(return_value=httpx.Response(404))
    saved = respx_mock.get("https://letterboxd.com/ja_salvo/rss/")
    waits: list[float] = []

    with httpx.Client() as client:
        report = collect_feeds(
            ["primeira", "ja_salvo", "nome inválido", "segunda", "sumiu"], tmp_path, client, 2.5, waits.append
        )

    assert report.fetched == ["primeira", "segunda"]
    assert report.cached == ["ja_salvo"]
    assert report.invalid == ["nome inválido"]
    assert report.not_found == ["sumiu"]
    assert waits == [2.5, 2.5]
    assert not saved.called
    assert feed_path(tmp_path, "segunda").read_bytes() == FEED
    assert not feed_path(tmp_path, "sumiu").exists()
