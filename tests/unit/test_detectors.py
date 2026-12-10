from dataclasses import replace
from datetime import date

import pytest

from perfil_cinefilo.analysis.detectors.base import AnalysisContext
from perfil_cinefilo.analysis.detectors.registry import DETECTORS
from perfil_cinefilo.analysis.scoring import score_finding
from perfil_cinefilo.domain.film import DatedMovement, Film, WikidataEntity
from perfil_cinefilo.domain.finding import Finding
from perfil_cinefilo.domain.library import Library, Mode, Viewing
from support.libraries import analysis_config, film
from support.libraries import library as bare_library

CONFIG = analysis_config()
RECENT_VIEWING = (Viewing(1, date(2026, 6, 1), None, False),)


def library(
    films: list[Film],
    ratings: dict[int, float] | None = None,
    liked: set[int] | None = None,
    mode: Mode = Mode.QUICK,
) -> Library:
    # Com um registro de 2026, o ano de referência (RN-58b) não depende dos filmes do teste
    return replace(bare_library(films, ratings, liked, mode), viewings=RECENT_VIEWING)


BY_ID = {detector.identifier: detector for detector in DETECTORS}


def director(person_id: int, gender: int = 2) -> dict[str, object]:
    return {
        "cast": [],
        "crew": [{"id": person_id, "name": f"Pessoa {person_id}", "gender": gender, "job": "Director"}],
    }


def plain(movie_id: int, **overrides: object) -> Film:
    defaults: dict[str, object] = {
        "release_date": "2010-01-01",
        "vote_count": 20_000,
        "vote_average": 7.0,
        "credits": director(1_000 + movie_id),
        "origin_country": ["US"],
        "original_language": "en",
    }
    return film(movie_id, **(defaults | overrides))


def base_films(count: int = 10) -> list[Film]:
    return [plain(index) for index in range(1, count + 1)]


def film_slot(finding: Finding, name: str) -> Film:
    value = finding.slots[name]
    assert isinstance(value, Film)
    return value


def run(name: str, subject: Library):
    return BY_ID[name].run(AnalysisContext(subject, CONFIG))


def assert_eligible_confidence(name: str, subject: Library) -> None:
    # RN-53: no limiar de disparo, a confiança já precisa passar de 0,50
    findings = run(name, subject)
    assert findings, f"{name} deveria disparar"
    scored = score_finding(findings[0], CONFIG.detectors[name], CONFIG.scoring, None)
    assert scored.confidence >= CONFIG.scoring.eligible_confidence


def test_every_detector_has_settings_and_texts():
    from perfil_cinefilo.domain.locale import Locale
    from perfil_cinefilo.texts.messages import load_messages

    for locale in Locale:
        entries = load_messages(locale).entries
        for detector in DETECTORS:
            assert detector.identifier in CONFIG.detectors
            assert f"findings.{detector.identifier}" in entries


def test_director_never_disappoints_fires_at_three_quick_films():
    films = base_films() + [plain(100 + index, credits=director(7)) for index in range(3)]
    ratings = {100: 4.0, 101: 4.5, 102: 5.0}
    subject = library(films, ratings=ratings)

    assert [finding.slots["count"] for finding in run("director_never_disappoints", subject)] == [3]
    assert_eligible_confidence("director_never_disappoints", subject)
    assert run("director_never_disappoints", library(films, ratings=ratings | {102: 3.5})) == []
    assert run("director_never_disappoints", library(films, ratings={100: 4.0, 101: 4.5})) == []


def test_director_grudge_needs_a_low_average():
    films = base_films() + [plain(100 + index, credits=director(7)) for index in range(3)]

    subject = library(films, ratings={100: 2.0, 101: 2.5, 102: 2.0})

    finding = run("director_grudge", subject)[0]
    assert finding.magnitude == pytest.approx(3 * (3 - 13 / 6))
    assert_eligible_confidence("director_grudge", subject)
    assert run("director_grudge", library(films, ratings={100: 3.0, 101: 3.0, 102: 2.0})) == []


def test_women_directors_needs_share_and_sample():
    films = base_films(7) + [plain(100 + index, credits=director(50 + index, gender=1)) for index in range(3)]

    assert run("women_directors", library(films))[0].magnitude == pytest.approx(0.3)
    assert_eligible_confidence("women_directors", library(films))
    assert run("women_directors", library(films[:9])) == []
    assert run("women_directors", library(base_films())) == []


def test_rn41a_deepest_cut_ignores_recent_releases():
    films = [*base_films(), plain(50, vote_count=4, release_date="1999-01-01")]
    recent = [*base_films(), plain(50, vote_count=4, release_date="2026-01-01")]
    assert run("deepest_cut", library(films))[0].slots["votes"] == 4
    assert_eligible_confidence("deepest_cut", library(films))
    assert run("deepest_cut", library(recent)) == []
    assert run("deepest_cut", library(base_films())) == []


def test_hidden_treasure_and_obscure_share():
    obscure = [plain(index, vote_count=30) for index in range(101, 107)] + base_films(4)

    treasure = run("hidden_treasure", library(obscure, ratings={101: 5.0, 102: 4.5, 3: 5.0}))
    assert treasure[0].magnitude == 2
    assert run("hidden_treasure", library(obscure, ratings={101: 4.0})) == []
    assert run("obscure_share", library(obscure))[0].magnitude == pytest.approx(0.6)
    assert_eligible_confidence("obscure_share", library(obscure))
    assert run("obscure_share", library(base_films())) == []


def test_rn25_personal_canon_and_heresy_compare_with_the_world():
    films = [*base_films(), plain(60, vote_average=5.5), plain(61, vote_average=8.5, vote_count=90_000)]
    ratings = {index: 3.5 for index in range(1, 11)} | {60: 5.0, 61: 1.0}
    subject = library(films, ratings=ratings)

    canon = run("personal_canon", subject)[0]
    heresy = run("personal_heresy", subject)[0]
    assert film_slot(canon, "film").tmdb_id == 60
    assert canon.magnitude == pytest.approx(4.5)
    assert film_slot(heresy, "film").tmdb_id == 61
    assert heresy.magnitude == pytest.approx(6.5)
    assert_eligible_confidence("personal_canon", subject)
    assert run("personal_canon", library(base_films(), ratings={1: 3.5})) == []


def test_country_and_language_counts_use_quick_thresholds():
    languages = ["en", "ja", "fr", "de", "it", "es", "ko", "pt", "ru", "zh", "sv", "pl", "fa"]
    films = [
        plain(index, origin_country=[code.upper()], original_language=language)
        for index, (code, language) in enumerate(zip(languages, languages, strict=True), start=1)
    ]

    assert run("country_count", library(films))[0].magnitude == 13
    assert run("language_count", library(films))[0].magnitude == 13
    assert_eligible_confidence("country_count", library(films))
    assert run("country_count", library(films[:12])) == []
    assert run("country_count", library(films, mode=Mode.COMPLETE)) == []


def test_time_detectors():
    old = [
        *base_films(),
        plain(70, release_date="1927-01-01"),
        plain(71, release_date="1902-01-01", runtime=14),
    ]
    long = [*base_films(), plain(72, runtime=432)]

    oldest = run("oldest_film", library(old))[0]
    assert oldest.slots["year"] == 1902
    assert oldest.magnitude == 1940 - 1902
    assert run("silent_era", library(old))[0].magnitude == 2
    assert run("longest_film", library(long))[0].slots["runtime"] == 432
    for name, subject in (
        ("oldest_film", library(old)),
        ("silent_era", library(old)),
        ("longest_film", library(long)),
    ):
        assert_eligible_confidence(name, subject)
    assert run("oldest_film", library(base_films())) == []
    assert run("silent_era", library(old[:-1])) == []


def test_movement_passport_counts_direct_and_inferred_movements():
    wave = WikidataEntity("Q1", "Nouvelle Vague", "French New Wave")
    neorealism = WikidataEntity("Q2", "Neorrealismo", "Italian neorealism")
    films = [
        *base_films(),
        plain(80, release_date="1960-01-01", movements=()),
        plain(81, release_date="1948-01-01"),
    ]
    films[-2] = replace(films[-2], director_movements=(DatedMovement(wave, 1958, 1962),))
    films[-1] = replace(films[-1], movements=(neorealism,))

    finding = run("movement_passport", library(films))[0]

    assert finding.magnitude == 2
    assert_eligible_confidence("movement_passport", library(films))
    assert run("movement_passport", library(films[:-1])) == []


def test_highbrow_lowbrow_is_complete_mode_only():
    palme = WikidataEntity("Q179808", "Palma de Ouro", "Palme d'Or")
    films = [
        *base_films(),
        replace(plain(90, vote_average=7.4), awards=(palme,)),
        plain(91, vote_average=5.2),
    ]
    ratings = {90: 5.0, 91: 5.0}

    assert run("highbrow_lowbrow", library(films, ratings=ratings)) == []
    finding = run("highbrow_lowbrow", library(films, ratings=ratings, mode=Mode.COMPLETE))[0]
    assert film_slot(finding, "highbrow").tmdb_id == 90
    assert_eligible_confidence("highbrow_lowbrow", library(films, ratings=ratings, mode=Mode.COMPLETE))
