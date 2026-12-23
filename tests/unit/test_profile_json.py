import json
from dataclasses import dataclass, replace
from typing import Any, cast

import pytest

from perfil_cinefilo.analysis.engine import Profile, build_profile
from perfil_cinefilo.domain.film import Film, Gender, Person
from perfil_cinefilo.domain.finding import Finding, Intensity, ScoredFinding, Theme
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.domain.portrait import (
    Conflict,
    ConflictSide,
    CountryPresence,
    Credits,
    DecadePresence,
    PersonPresence,
    Places,
    Portrait,
    Temperament,
    TemperamentReading,
    Timeline,
    TraitReading,
)
from perfil_cinefilo.presentation.profile_json import (
    EVIDENCE_FILMS_SHOWN,
    Coverage,
    ProfileJson,
    Versions,
    profile_to_json,
    serialize_profile,
)
from perfil_cinefilo.texts.bank import TextBank
from perfil_cinefilo.texts.findings import FindingText
from perfil_cinefilo.texts.portrait_text import ConflictText, PortraitText
from support.contract import contract_differences, contract_example
from support.libraries import analysis_config, film, library


@dataclass(frozen=True)
class FakeBank:
    locale: Locale

    def temperament_name(self, temperament: Temperament) -> str:
        return f"{temperament.value} ({self.locale.value})"

    def trait_name(self, trait: str) -> str:
        return trait

    def country_name(self, code: str) -> str:
        return code


FILMS = [film(movie_id, release_date=f"{1950 + movie_id}-01-01") for movie_id in range(1, 11)]
CONFLICT_TEXT = ConflictText("Porões", "Beijos", "Um lado tranca a porta.")
TEXT = PortraitText(
    persona="Beijo no Escuro",
    tagline="Um filme sobre a porta trancada.",
    reading=("Primeiro parágrafo com *Stalker*.", "Segundo, com **destaque**."),
    verdict="Aposto que sim.",
    conflict=CONFLICT_TEXT,
    temperaments="O medo manda.",
    directors="É relacionamento.",
    timeline="Sua casa.",
    places="Um país.",
)


def presence(person_id: int, films: tuple[Film, ...] = ()) -> PersonPresence:
    return PersonPresence(Person(person_id, f"Pessoa {person_id}", Gender.UNKNOWN), 3, films)


def portrait(**overrides: Any) -> Portrait:
    trait = TraitReading("slashers", Temperament.FEAR, 4, 0.4, 1.5, tuple(FILMS[:3]))
    complete = Portrait(
        username="pessoa_teste",
        film_count=10,
        total_minutes=1_621,
        temperaments=tuple(TemperamentReading(temperament, 5, 1 / 3, 2 / 3) for temperament in Temperament),
        traits=(trait,),
        conflict=Conflict(
            ConflictSide(Temperament.FEAR, (trait,), FILMS[0]),
            ConflictSide(Temperament.ROMANCE, (), FILMS[1]),
        ),
        absent=None,
        directors=(presence(1, tuple(FILMS[:2])),),
        timeline=Timeline((DecadePresence(1950, 9),), 10, 1950, FILMS[0], tuple(FILMS[:3])),
        places=Places(1, (CountryPresence("SU", 10),)),
        credits=Credits(presence(1), presence(2), presence(3), presence(4), (presence(5),)),
        habits=(),
        fingerprint="abc",
    )
    return replace(complete, **overrides)


def scored_finding(evidence: tuple[int, ...]) -> ScoredFinding:
    return ScoredFinding(
        finding=Finding("longest_film", Theme.TIME, 1.0, 10, {}, evidence),
        surprise=0.9,
        confidence=0.9,
        score=0.81,
        eligible=True,
        intensity=Intensity.MEDIUM,
        provisional=True,
    )


def profile(portrait_overrides: dict[str, Any] | None = None, evidence: tuple[int, ...] = (1, 2)) -> Profile:
    shelf = library(FILMS, ratings={1: 4.5})
    return replace(
        build_profile(shelf, analysis_config(), None),
        portrait=portrait(**(portrait_overrides or {})),
        selected=(scored_finding(evidence),),
    )


def rendered(profile: Profile, locale: Locale = Locale.PORTUGUESE, text: PortraitText = TEXT) -> ProfileJson:
    return profile_to_json(
        profile,
        text,
        [FindingText("Texto da observação.", "Texto curto.")],
        cast(TextBank, FakeBank(locale)),
        photos={1: "/rosto.jpg", 2: None},
        coverage=Coverage(films=12, matched=10, unmatched=2, rated=1),
        versions=Versions(engine="1", population=None, texts="1"),
        warnings=["2 filmes ficaram de fora."],
    )


def test_a_complete_profile_has_exactly_the_shape_of_the_contract():
    assert contract_differences(rendered(profile()), contract_example()) == []


def test_the_smallest_profile_still_follows_the_contract():
    empty = {
        "traits": (),
        "conflict": None,
        "directors": (),
        "timeline": None,
        "places": Places(0, ()),
        "credits": Credits(None, None, None, None, ()),
    }
    text = replace(TEXT, conflict=None, directors=None, timeline=None, places=None)

    result = rendered(profile(empty), text=text)

    assert contract_differences(result, contract_example()) == []
    assert result["conflict"] is None
    assert result["timeline"] is None
    assert result["directors"] == {"people": [], "text": ""}


def test_the_comparison_notices_a_missing_key_a_wrong_type_and_an_unexpected_null():
    broken = rendered(profile())
    del broken["persona"]["tagline"]
    broken["totals"]["hours"] = "27"
    broken["reading"]["verdict"] = None

    differences = contract_differences(broken, contract_example())

    assert sorted(difference.split(":")[0] for difference in differences) == [
        "persona.tagline",
        "reading.verdict",
        "totals.hours",
    ]


def test_rn90_the_same_input_gives_the_same_bytes_with_sorted_keys():
    first, second = serialize_profile(rendered(profile())), serialize_profile(rendered(profile()))

    assert first.encode("utf-8") == second.encode("utf-8")
    assert list(json.loads(first)) == sorted(json.loads(first))


@pytest.mark.parametrize(
    ("locale", "title"), [(Locale.PORTUGUESE, "Stalker (Brasil)"), (Locale.ENGLISH, "Stalker")]
)
def test_rn65_film_titles_follow_the_locale(locale: Locale, title: str):
    result = rendered(profile(), locale)

    assert result["locale"] == locale.value
    assert result["conflict"]["first"]["film"]["title"] == title
    assert result["findings"][0]["evidence"][0]["title"] == title


def test_ratings_and_photos_are_null_when_unknown():
    result = rendered(profile())
    first, second = result["findings"][0]["evidence"]

    assert (first["rating"], second["rating"]) == (4.5, None)
    assert result["credits"]["director"]["photo_path"] == "/rosto.jpg"
    assert result["credits"]["writer"]["photo_path"] is None
    assert result["credits"]["cast"][0]["photo_path"] is None


def test_evidence_shows_a_few_known_films():
    result = rendered(profile(evidence=(999, *range(1, 11))))

    evidence = result["findings"][0]["evidence"]
    assert [item["tmdb_id"] for item in evidence] == list(range(1, EVIDENCE_FILMS_SHOWN + 1))


def test_numbers_are_rounded_so_the_file_does_not_depend_on_the_last_decimals():
    result = rendered(profile())

    assert result["temperaments"]["items"][0]["level"] == 0.67
    assert result["temperaments"]["items"][0]["share"] == 0.3333
    assert result["totals"] == {"films": 10, "hours": 27}
