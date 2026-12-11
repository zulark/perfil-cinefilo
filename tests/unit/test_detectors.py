import math
from dataclasses import replace
from datetime import date

import pytest

from perfil_cinefilo.analysis.detectors.base import AnalysisContext
from perfil_cinefilo.analysis.detectors.registry import DETECTORS
from perfil_cinefilo.analysis.scoring import score_finding
from perfil_cinefilo.domain.film import DatedMovement, Film, WikidataEntity
from perfil_cinefilo.domain.finding import Finding
from perfil_cinefilo.domain.library import Library, Viewing
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.texts.messages import load_messages
from support.libraries import analysis_config, film
from support.libraries import library as bare_library

# Os casos de borda saem do analysis.toml: recalibrar muda os números, não os testes
CONFIG = analysis_config()
RECENT_VIEWING = (Viewing(1, date(2026, 6, 1), None, False),)
BY_ID = {detector.identifier: detector for detector in DETECTORS}


def value(detector: str, name: str) -> float:
    return CONFIG.detectors[detector].value(name)


def count(detector: str, name: str) -> int:
    return math.ceil(value(detector, name))


def library(films: list[Film], ratings: dict[int, float] | None = None) -> Library:
    # Com um registro de 2026, o ano de referência (RN-58b) não depende dos filmes do teste
    return replace(bare_library(films, ratings), viewings=RECENT_VIEWING)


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


def base_films(total: int = 10) -> list[Film]:
    return [plain(index) for index in range(1, total + 1)]


def codes(total: int) -> list[str]:
    return [f"{chr(97 + index // 26)}{chr(97 + index % 26)}" for index in range(total)]


def film_slot(finding: Finding, name: str) -> Film:
    slot = finding.slots[name]
    assert isinstance(slot, Film)
    return slot


def run(name: str, subject: Library) -> list[Finding]:
    return BY_ID[name].run(AnalysisContext(subject, CONFIG))


def assert_fires_with_eligible_confidence(name: str, subject: Library) -> Finding:
    # RN-53: no limiar de disparo, a confiança já precisa passar da régua
    findings = run(name, subject)
    assert findings, f"{name} deveria disparar"
    scored = score_finding(findings[0], CONFIG.detectors[name], CONFIG.scoring, None)
    assert scored.confidence >= CONFIG.scoring.eligible_confidence
    return findings[0]


def test_every_detector_has_settings_and_texts():
    for locale in Locale:
        entries = load_messages(locale).entries
        for detector in DETECTORS:
            assert detector.identifier in CONFIG.detectors
            assert f"findings.{detector.identifier}" in entries


def test_director_never_disappoints_needs_every_rating_above_the_bar():
    name = "director_never_disappoints"
    total, bar = count(name, "minimum_films"), value(name, "minimum_rating")
    films = base_films() + [plain(100 + index, credits=director(7)) for index in range(total)]
    ratings = {100 + index: bar for index in range(total)}

    finding = assert_fires_with_eligible_confidence(name, library(films, ratings))

    assert finding.slots["count"] == total
    assert run(name, library(films, ratings | {100: bar - 0.5})) == []
    assert run(name, library(films, {key: rating for key, rating in ratings.items() if key != 100})) == []


def test_director_grudge_needs_a_low_average():
    name = "director_grudge"
    total, ceiling = count(name, "minimum_films"), value(name, "maximum_average")
    films = base_films() + [plain(100 + index, credits=director(7)) for index in range(total)]

    finding = assert_fires_with_eligible_confidence(
        name, library(films, {100 + index: ceiling for index in range(total)})
    )

    assert finding.magnitude == pytest.approx(total * (3 - ceiling))
    assert run(name, library(films, {100 + index: ceiling + 0.5 for index in range(total)})) == []


def test_women_directors_needs_share_and_sample():
    name = "women_directors"
    total = count(name, "minimum_films")
    women = math.ceil(value(name, "minimum_share") * total)
    films = base_films(total - women) + [
        plain(100 + index, credits=director(50 + index, gender=1)) for index in range(women)
    ]

    finding = assert_fires_with_eligible_confidence(name, library(films))

    assert finding.magnitude == pytest.approx(women / total)
    assert run(name, library(films[1:])) == []
    assert run(name, library(base_films(total))) == []


def test_rn41a_hidden_treasure_is_a_share_of_the_ratings_and_cites_the_most_voted_one():
    name = "hidden_treasure"
    bar, votes = value(name, "minimum_rating"), count(name, "maximum_votes") - 1
    treasures = count(name, "minimum_films")
    films = base_films() + [plain(7_000 + index, vote_count=votes - index) for index in range(treasures)]
    others = {index: 3.0 for index in range(1, 11)}
    ratings = others | {7_000 + index: bar for index in range(treasures)}

    finding = assert_fires_with_eligible_confidence(name, library(films, ratings))

    assert finding.magnitude == pytest.approx(treasures / (10 + treasures))
    assert film_slot(finding, "film").tmdb_id == 7_000
    assert run(name, library(films, ratings | {7_000: bar - 0.5})) == []
    recent = [*films[:-1], plain(7_000 + treasures - 1, vote_count=1, release_date="2026-01-01")]
    assert run(name, library(recent, ratings)) == []
    crowd = math.ceil(treasures / value(name, "minimum_share")) + 1
    many = base_films(crowd) + films[10:]
    assert run(name, library(many, {index: 3.0 for index in range(1, crowd + 1)} | ratings)) == []


def test_obscure_share_needs_share_and_sample():
    name = "obscure_share"
    total = count(name, "minimum_films")
    obscure = math.ceil(value(name, "minimum_share") * total)
    films = [plain(100 + index, vote_count=count(name, "maximum_votes") - 1) for index in range(obscure)]
    films += base_films(total - obscure)

    finding = assert_fires_with_eligible_confidence(name, library(films))

    assert finding.magnitude == pytest.approx(obscure / total)
    assert run(name, library(films[1:])) == []
    assert run(name, library(base_films(total))) == []


def test_rn25_personal_canon_and_heresy_compare_with_the_world():
    canon_gap, heresy_gap = (
        value("personal_canon", "minimum_difference"),
        value("personal_heresy", "minimum_difference"),
    )
    heresy_world = max(value("personal_heresy", "minimum_world_rating"), 1 + heresy_gap)
    votes = max(value("personal_canon", "minimum_votes"), value("personal_heresy", "minimum_votes"))
    films = [
        *base_films(),
        plain(60, vote_average=10 - canon_gap, vote_count=votes),
        plain(61, vote_average=heresy_world, vote_count=votes),
    ]
    subject = library(films, {index: 3.5 for index in range(1, 11)} | {60: 5.0, 61: 0.5})

    canon = assert_fires_with_eligible_confidence("personal_canon", subject)
    heresy = assert_fires_with_eligible_confidence("personal_heresy", subject)

    assert film_slot(canon, "film").tmdb_id == 60
    assert canon.magnitude == pytest.approx(canon_gap)
    assert film_slot(heresy, "film").tmdb_id == 61
    assert heresy.magnitude == pytest.approx(heresy_world - 1)
    assert run("personal_canon", library(base_films(), {1: 3.5})) == []


def breadth_films(detector: str, distinct_key: str) -> tuple[list[Film], int]:
    # Longas no mínimo exigido, com o número de valores distintos que alcança a amplitude mínima
    total = count(detector, "minimum_films")
    distinct = math.ceil(value(detector, "minimum_breadth") * math.sqrt(total))
    films = [
        plain(index + 1, origin_country=[code.upper()], original_language=code)
        for index, code in enumerate(codes(distinct))
    ]
    # O resto repete o primeiro país e idioma, para não somar valores distintos
    filler = codes(1)[0]
    films += [
        plain(10_000 + index, origin_country=[filler.upper()], original_language=filler)
        for index in range(total - distinct)
    ]
    return films, distinct


def test_country_and_language_breadth_is_divided_by_the_square_root_of_the_library():
    for detector in ("country_count", "language_count"):
        films, distinct = breadth_films(detector, "minimum_breadth")
        total = len(films)

        finding = assert_fires_with_eligible_confidence(detector, library(films))

        assert finding.slots["count"] == distinct
        assert finding.magnitude == pytest.approx(distinct / math.sqrt(total))
        filler = codes(1)[0]
        assert (
            run(
                detector,
                library(
                    # Troca o último valor distinto por um repetido: um a menos que o necessário
                    [
                        *films[: distinct - 1],
                        *films[distinct:],
                        plain(9_999, origin_country=[filler.upper()], original_language=filler),
                    ]
                ),
            )
            == []
        )
        assert run(detector, library(films[:-1])) == []


def test_time_detectors_look_only_at_features():
    before = count("oldest_film", "before_year")
    silent_before, silent_total = count("silent_era", "before_year"), count("silent_era", "minimum_films")
    silent = [
        plain(7_000 + index, release_date=f"{silent_before - 1 - index}-01-01")
        for index in range(silent_total)
    ]
    old = [*base_films(), plain(69, release_date=f"{before - 1}-01-01")]
    lumiere = plain(68, release_date="1895-01-01", runtime=1)
    runtime = count("longest_film", "minimum_runtime")

    oldest = assert_fires_with_eligible_confidence("oldest_film", library([*old, lumiere]))
    assert oldest.slots["year"] == before - 1
    assert oldest.magnitude == 1
    silent_library = library([*base_films(), *silent])
    assert assert_fires_with_eligible_confidence("silent_era", silent_library).magnitude == pytest.approx(
        silent_total / (10 + silent_total)
    )
    longest = assert_fires_with_eligible_confidence(
        "longest_film", library([*base_films(), plain(72, runtime=runtime)])
    )
    assert longest.slots["runtime"] == runtime
    assert run("oldest_film", library([*base_films(), lumiere])) == []
    assert run("silent_era", library([*base_films(), *silent[1:]])) == []
    crowd = math.ceil(silent_total / value("silent_era", "minimum_share"))
    assert run("silent_era", library([*base_films(crowd + 1), *silent])) == []
    assert run("longest_film", library([*base_films(), plain(72, runtime=runtime - 1)])) == []


def test_movement_passport_counts_direct_and_inferred_movements():
    name = "movement_passport"
    total, each = count(name, "minimum_films"), count(name, "minimum_films_each")
    movements = max(
        count(name, "minimum_movements"), math.ceil(value(name, "minimum_breadth") * math.sqrt(total))
    )
    entities = [
        WikidataEntity(f"Q{index}", f"Movimento {index}", f"Movement {index}") for index in range(movements)
    ]
    films: list[Film] = []
    for position, entity in enumerate(entities):
        for copy in range(each):
            movie = plain(100 + position * 10 + copy, release_date="1960-01-01")
            if position == 0:
                # O primeiro movimento chega pelo diretor, dentro do período (RN-48)
                movie = replace(movie, director_movements=(DatedMovement(entity, 1958, 1962),))
            else:
                movie = replace(movie, movements=(entity,))
            films.append(movie)
    films += [plain(5000 + index) for index in range(total - len(films))]

    finding = assert_fires_with_eligible_confidence(name, library(films))

    assert finding.slots["count"] == movements
    assert finding.magnitude == pytest.approx(movements / math.sqrt(total))
    assert run(name, library([*films[1:], plain(9000)])) == []
    assert run(name, library(films[:-1])) == []


def test_highbrow_lowbrow_pairs_a_canon_film_with_a_lowbrow_one():
    name = "highbrow_lowbrow"
    palme = WikidataEntity("Q179808", "Palma de Ouro", "Palme d'Or")
    lowbrow = plain(
        91,
        vote_average=value(name, "lowbrow_world_rating") - 0.5,
        vote_count=count(name, "lowbrow_minimum_votes"),
    )
    films = [*base_films(), replace(plain(90, vote_average=7.4), awards=(palme,)), lowbrow]
    top = value(name, "top_rating")

    finding = assert_fires_with_eligible_confidence(name, library(films, {90: top, 91: top}))

    assert film_slot(finding, "highbrow").tmdb_id == 90
    assert film_slot(finding, "lowbrow").tmdb_id == 91
    assert run(name, library(films, {90: top})) == []
