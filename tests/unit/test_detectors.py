import math
from dataclasses import replace
from datetime import date

import pytest

from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.analysis.detectors.registry import DETECTORS
from perfil_cinefilo.analysis.scoring import score_finding
from perfil_cinefilo.domain.film import DatedMovement, Film, Person, WikidataEntity
from perfil_cinefilo.domain.finding import Finding
from perfil_cinefilo.domain.library import Library, Viewing
from support.libraries import analysis_config, cast, crew, film, genres, keywords
from support.libraries import library as bare_library

# Os casos de borda saem do analysis.toml: recalibrar muda os números, não os testes
CONFIG = analysis_config()
RECENT_VIEWING = (Viewing(1, date(2026, 6, 1), None, False),)
BY_ID = {detector.identifier: detector for detector in DETECTORS}


def value(detector: str, name: str) -> float:
    return CONFIG.detectors[detector].value(name)


def count(detector: str, name: str) -> int:
    return math.ceil(value(detector, name))


def library(
    films: list[Film], ratings: dict[int, float] | None = None, liked: set[int] | None = None
) -> Library:
    # Com um registro de 2026, o ano de referência (RN-58b) não depende dos filmes do teste
    return replace(bare_library(films, ratings, liked), viewings=RECENT_VIEWING)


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


def person_slot(finding: Finding, name: str) -> Person:
    slot = finding.slots[name]
    assert isinstance(slot, Person)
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


def test_rn50_every_detector_has_settings_and_every_setting_has_a_detector():
    assert set(BY_ID) == set(CONFIG.detectors)
    assert len(BY_ID) == len(DETECTORS) == 23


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


def test_rn58c_country_and_language_breadth_is_divided_by_the_square_root_of_the_library():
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
    # Os primeiros pôsteres são dos dois movimentos citados no texto
    assert {movie_id // 10 for movie_id in finding.evidence[:2]} == {10, 11}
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


def frequency(detector: str, total: int) -> int:
    # Menor número de filmes que passa pelo mínimo e pela amplitude numa estante de "total" longas
    needed = math.ceil(value(detector, "minimum_breadth") * math.sqrt(total))
    return max(count(detector, "minimum_films"), needed)


def test_rn58c_actor_devotion_ignores_voices_and_is_divided_by_the_library_size():
    name = "actor_devotion"
    total = 100
    needed = frequency(name, total)

    def shelf(starring: int, **overrides: object) -> list[Film]:
        starred = [
            plain(500 + index, credits={"cast": cast(7), "crew": crew("Director", 600 + index)}, **overrides)
            for index in range(starring)
        ]
        return [*starred, *base_films(total - starring)]

    finding = assert_fires_with_eligible_confidence(name, library(shelf(needed), {500: 5.0}))

    assert finding.slots["count"] == needed
    assert film_slot(finding, "film").tmdb_id == 500
    assert finding.evidence[0] == 500
    assert finding.magnitude == pytest.approx(needed / math.sqrt(total))
    assert run(name, library(shelf(needed - 1))) == []
    assert run(name, library(shelf(needed, genres=genres(16)))) == []
    small = shelf(needed)[: count(name, "minimum_films") - 1]
    assert run(name, library(small)) == []


def test_threads_need_many_films_and_several_directors():
    for name, job in (
        ("cinematographer_thread", "Director of Photography"),
        ("composer_thread", "Original Music Composer"),
    ):
        total = 100
        needed, directors = frequency(name, total), count(name, "minimum_directors")

        def shelf(films: int, different: int, person: int = 7, job: str = job) -> list[Film]:
            credited = [
                plain(
                    500 + index,
                    credits={
                        "cast": [],
                        "crew": [*crew("Director", 600 + index % different), *crew(job, person)],
                    },
                )
                for index in range(films)
            ]
            return [*credited, *base_films(100 - films)]

        finding = assert_fires_with_eligible_confidence(name, library(shelf(needed, directors), {501: 4.5}))

        assert finding.slots["count"] == needed
        assert finding.slots["directors"] == directors
        assert film_slot(finding, "film").tmdb_id == 501
        assert run(name, library(shelf(needed, directors - 1))) == []
        assert run(name, library(shelf(needed - 1, directors))) == []


def test_rn58d_composer_thread_skips_the_composers_everyone_has():
    ubiquitous = min(CONFIG.signals.default_composers)
    films = [
        plain(
            500 + index,
            credits={
                "cast": [],
                "crew": [*crew("Director", 600 + index), *crew("Original Music Composer", ubiquitous)],
            },
        )
        for index in range(60)
    ]

    assert run("composer_thread", library([*films, *base_films(40)])) == []


def test_director_actor_duo_counts_films_made_together():
    name = "director_actor_duo"
    total = 100
    needed = frequency(name, total)

    def shelf(together: int) -> list[Film]:
        films = [
            plain(500 + index, credits={"cast": cast(7), "crew": crew("Director", 8)})
            for index in range(together)
        ]
        # O ator tem outros filmes, com outros diretores: não contam para a dupla
        films += [
            plain(550 + index, credits={"cast": cast(7), "crew": crew("Director", 650 + index)})
            for index in range(5)
        ]
        return [*films, *base_films(total - len(films))]

    finding = assert_fires_with_eligible_confidence(name, library(shelf(needed)))

    assert finding.slots["count"] == needed
    assert person_slot(finding, "director").tmdb_id == 8
    assert person_slot(finding, "actor").tmdb_id == 7
    assert run(name, library(shelf(needed - 1))) == []
    alone = [plain(index, credits={"cast": cast(8), "crew": crew("Director", 8)}) for index in range(1, 21)]
    assert run(name, library(alone)) == []


def test_rn58b_decade_home_only_speaks_when_home_is_not_recent():
    name = "decade_home"
    total, recent = count(name, "minimum_films"), count(name, "recent_decades")
    home = 2020 - 10 * recent

    def shelf(decade: int, size: int) -> list[Film]:
        return [plain(index + 1, release_date=f"{decade}-01-01") for index in range(size)]

    finding = assert_fires_with_eligible_confidence(name, library(shelf(home, total), {5: 5.0}))

    assert (finding.slots["decade"], finding.slots["count"]) == (home, total)
    assert finding.magnitude == pytest.approx(1)
    assert film_slot(finding, "film").tmdb_id == 5
    assert run(name, library(shelf(home + 10, total))) == []
    assert run(name, library(shelf(home, total - 1))) == []


def test_decade_gap_points_to_the_latest_hole():
    name = "decade_gap"
    total, earliest = count(name, "minimum_films"), count(name, "earliest_decade")
    decades = list(range(earliest, 2020, 10))

    def shelf(size: int, *missing: int) -> list[Film]:
        present = [decade for decade in decades if decade not in missing]
        return [
            plain(index + 1, release_date=f"{present[index % len(present)]}-01-01") for index in range(size)
        ]

    finding = assert_fires_with_eligible_confidence(name, library(shelf(total, 1940, 1960)))

    assert (finding.slots["decade"], finding.slots["total"]) == (1960, total)
    assert finding.magnitude > run(name, library(shelf(total, 1940)))[0].magnitude
    assert run(name, library(shelf(total))) == []
    assert run(name, library(shelf(total - 1, 1960))) == []


def test_rn58d_country_affair_leaves_out_the_countries_everyone_has():
    name = "country_affair"
    total = count(name, "minimum_films")
    needed = math.ceil(value(name, "minimum_share") * total)
    default = min(CONFIG.signals.default_countries)

    def shelf(size: int, abroad: int) -> list[Film]:
        return [
            plain(index + 1, origin_country=["FR"] if index < abroad else [default]) for index in range(size)
        ]

    finding = assert_fires_with_eligible_confidence(name, library(shelf(total, needed), {2: 5.0}))

    assert (finding.slots["country"], finding.slots["count"]) == ("FR", needed)
    assert finding.magnitude == pytest.approx(needed / total)
    assert film_slot(finding, "film").tmdb_id == 2
    assert run(name, library(shelf(total, needed - 1))) == []
    assert run(name, library(shelf(total - 1, needed))) == []


def slasher(movie_id: int) -> Film:
    return plain(movie_id, keywords=keywords("slasher"), genres=genres(27))


def rated_shelf(
    detector: str, trait_rating: float, other_rating: float, minimum: int = 0
) -> tuple[list[Film], dict[int, float]]:
    # Metade da estante é do traço; as notas de cada metade dão a diferença para a média da pessoa
    half = max(minimum, count(detector, "minimum_films"), math.ceil(value(detector, "minimum_rated") / 2))
    films = [slasher(500 + index) for index in range(half)] + [
        plain(index + 1, keywords=keywords(), genres=[]) for index in range(half)
    ]
    ratings = {item.tmdb_id: trait_rating if item.tmdb_id >= 500 else other_rating for item in films}
    return films, ratings


def test_rn51a_trait_loved_and_complaint_compare_with_the_persons_own_average():
    for name, high, low in (("trait_loved", 5.0, 2.0), ("trait_complaint", 1.0, 4.0)):
        films, ratings = rated_shelf(name, high, low)

        finding = assert_fires_with_eligible_confidence(name, library(films, ratings))

        assert finding.slots["trait"] == "slashers"
        assert finding.slots["average"] == high
        assert finding.slots["count"] == len(films) // 2
        assert run(name, library(films, dict.fromkeys(ratings, 3.0))) == []
        few = dict(list(ratings.items())[: count(name, "minimum_films") - 1])
        assert run(name, library(films, few)) == []
    films, ratings = rated_shelf("trait_loved", 5.0, 2.0)
    assert run("trait_complaint", library(films, ratings)) == []


def test_trait_liked_compares_likes_with_the_rest_of_the_shelf():
    name = "trait_liked"
    liked_total, other_total = count(name, "minimum_liked"), count(name, "minimum_liked") * 10
    liked = [slasher(500 + index) for index in range(liked_total)]
    others = [plain(index + 1, keywords=keywords(), genres=[]) for index in range(other_total)]
    likes = {item.tmdb_id for item in liked}

    finding = assert_fires_with_eligible_confidence(name, library([*liked, *others], liked=likes))

    assert (finding.slots["trait"], finding.slots["count"]) == ("slashers", liked_total)
    assert finding.magnitude >= value(name, "minimum_ratio")
    spread = [*liked, *(slasher(item.tmdb_id) for item in others)]
    assert run(name, library(spread, liked=likes)) == []
    assert run(name, library([*liked, *others], liked=set(sorted(likes)[1:]))) == []


def test_trait_liked_does_not_repeat_the_trait_that_won_on_ratings():
    films, ratings = rated_shelf("trait_loved", 5.0, 2.0, minimum=count("trait_liked", "minimum_liked"))
    others = [plain(5_000 + index, keywords=keywords(), genres=[]) for index in range(300)]
    likes = {item.tmdb_id for item in films if item.tmdb_id >= 500}

    assert run("trait_liked", library([*films, *others], liked=likes))
    assert run("trait_liked", library([*films, *others], ratings, liked=likes)) == []


def test_short_films_need_a_real_habit():
    name = "short_films"
    total = 100
    # Os curtas entram no total da estante, então o mínimo é procurado um a um
    needed = next(
        shorts
        for shorts in range(count(name, "minimum_films"), total)
        if shorts / math.sqrt(total) >= value(name, "minimum_breadth")
    )

    def shelf(shorts: int, size: int = total) -> list[Film]:
        return [plain(500 + index, runtime=12) for index in range(shorts)] + base_films(size - shorts)

    finding = assert_fires_with_eligible_confidence(name, library(shelf(needed), {503: 4.0}))

    assert finding.slots["count"] == needed
    assert film_slot(finding, "film").tmdb_id == 503
    assert run(name, library(shelf(needed - 1))) == []
    few = count(name, "minimum_films") - 1
    assert run(name, library(shelf(few, few))) == []


def test_animation_abroad_is_a_share_of_the_animations():
    name = "animation_abroad"
    total = count(name, "minimum_films")
    needed = math.ceil(value(name, "minimum_share") * total)

    def shelf(size: int, abroad: int) -> list[Film]:
        animations = [
            plain(500 + index, genres=genres(16), origin_country=["JP"] if index < abroad else ["US"])
            for index in range(size)
        ]
        return [*animations, *base_films(50)]

    finding = assert_fires_with_eligible_confidence(name, library(shelf(total, needed)))

    assert finding.slots["count"] == needed
    assert finding.magnitude == pytest.approx(needed / total)
    assert run(name, library(shelf(total, needed - 1))) == []
    assert run(name, library(shelf(total - 1, needed))) == []


def test_sequel_loyalty_is_a_share_of_the_library():
    name = "sequel_loyalty"
    total = count(name, "minimum_films")
    needed = math.ceil(value(name, "minimum_share") * total)
    sequel = keywords(min(CONFIG.signals.sequel_keywords))

    def shelf(size: int, sequels: int) -> list[Film]:
        return [plain(500 + index, keywords=sequel) for index in range(sequels)] + base_films(size - sequels)

    finding = assert_fires_with_eligible_confidence(name, library(shelf(total, needed)))

    assert finding.slots["count"] == needed
    assert finding.magnitude == pytest.approx(needed / total)
    assert run(name, library(shelf(total, needed - 1))) == []
    assert run(name, library(shelf(total - 1, needed))) == []
