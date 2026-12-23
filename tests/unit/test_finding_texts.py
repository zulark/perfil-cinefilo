import re

import pytest

from perfil_cinefilo.domain.film import Gender, Person, WikidataEntity
from perfil_cinefilo.domain.finding import Finding, Intensity, ScoredFinding, SlotValue, Theme
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.texts.bank import TextBankError, load_text_bank, template_fields
from perfil_cinefilo.texts.findings import SHORT_TEXT_LIMIT, render_finding
from support.portraits import titled_film

BANKS = {locale: load_text_bank(locale) for locale in Locale}
BOTH_LOCALES = pytest.mark.parametrize("locale", list(Locale))

LONG_FILM = titled_film(1, "Dr. Fantástico ou: Como Aprendi a Parar de Me Preocupar e Amar a Bomba", 1964)
OTHER_FILM = titled_film(2, "Jeanne Dielman, 23, Quai du Commerce, 1080 Bruxelles", 1975)
PERSON = Person(1, "Apichatpong Weerasethakul", Gender.MALE)
WOMAN = Person(2, "Emmanuelle Riva", Gender.FEMALE)
MOVEMENT = WikidataEntity("Q1", "neorrealismo italiano", "Italian neorealism")
OTHER_MOVEMENT = WikidataEntity("Q2", "expressionismo alemão", "German expressionist cinema")

# Os espaços de cada detector são contrato com analysis/detectors
DETECTOR_SLOTS: dict[str, dict[str, SlotValue]] = {
    "director_never_disappoints": {"director": PERSON, "count": 12, "lowest": 4.0},
    "director_grudge": {"director": PERSON, "count": 7, "average": 2.31},
    "women_directors": {"share": 0.314, "count": 327, "total": 1043},
    "oldest_film": {"film": LONG_FILM, "year": 1902},
    "silent_era": {"count": 34, "film": LONG_FILM},
    "longest_film": {"film": LONG_FILM, "runtime": 439},
    "movement_passport": {"count": 11, "first": MOVEMENT, "second": OTHER_MOVEMENT},
    "highbrow_lowbrow": {"highbrow": OTHER_FILM, "lowbrow": LONG_FILM},
    "country_count": {"count": 58, "total": 1043},
    "language_count": {"count": 39, "total": 1043},
    "actor_devotion": {"person": WOMAN, "count": 23, "film": LONG_FILM},
    "cinematographer_thread": {"person": PERSON, "count": 14, "directors": 9, "film": LONG_FILM},
    "composer_thread": {"person": PERSON, "count": 21, "directors": 13, "film": LONG_FILM},
    "director_actor_duo": {"director": PERSON, "actor": WOMAN, "count": 8, "film": LONG_FILM},
    "decade_home": {"decade": 1980, "share": 0.284, "count": 296, "film": LONG_FILM},
    "decade_gap": {"decade": 1930, "total": 1043},
    "country_affair": {"country": "KR", "share": 0.187, "count": 195, "film": LONG_FILM},
    "trait_loved": {"trait": "psychological_horror", "average": 4.43, "count": 52, "film": LONG_FILM},
    "trait_complaint": {"trait": "psychological_horror", "average": 2.71, "count": 52, "film": LONG_FILM},
    "trait_liked": {"trait": "psychological_horror", "count": 52, "film": LONG_FILM},
    "short_films": {"count": 128, "film": LONG_FILM},
    "animation_abroad": {"share": 0.614, "count": 81, "film": LONG_FILM},
    "sequel_loyalty": {"count": 143, "share": 0.137, "film": LONG_FILM},
}


def scored(detector: str, slots: dict[str, SlotValue], intensity: Intensity) -> ScoredFinding:
    finding = Finding(detector, Theme.AUTHORS, magnitude=1, sample_size=10, slots=slots)
    return ScoredFinding(finding, 0.9, 0.9, 0.9, eligible=True, intensity=intensity, provisional=False)


@BOTH_LOCALES
@pytest.mark.parametrize("detector", DETECTOR_SLOTS)
def test_rn60_every_detector_has_two_variants_per_intensity_and_a_short_one(locale: Locale, detector: str):
    for kind in (*(intensity.value for intensity in Intensity), "short"):
        assert len(BANKS[locale].variants[f"findings.{detector}.{kind}"]) >= 2, kind


@BOTH_LOCALES
def test_the_bank_has_no_text_for_a_detector_that_does_not_exist(locale: Locale):
    detectors = {key.split(".")[1] for key in BANKS[locale].variants if key.startswith("findings.")}

    assert detectors == set(DETECTOR_SLOTS)


@BOTH_LOCALES
@pytest.mark.parametrize("detector", DETECTOR_SLOTS)
def test_rn60_every_variant_renders_and_the_short_one_fits_the_card(locale: Locale, detector: str):
    for intensity in Intensity:
        for index in range(12):
            item = scored(detector, DETECTOR_SLOTS[detector], intensity)
            text = render_finding(item, BANKS[locale], f"pessoa {index}")
            assert text.text and text.short_text
            assert not re.search(r"[{}]|\s{2}", text.text + text.short_text)
            assert len(text.short_text) <= SHORT_TEXT_LIMIT


@BOTH_LOCALES
@pytest.mark.parametrize("detector", DETECTOR_SLOTS)
def test_every_variant_uses_only_the_slots_of_its_detector(locale: Locale, detector: str):
    for kind in (*(intensity.value for intensity in Intensity), "short"):
        for text in BANKS[locale].variants[f"findings.{detector}.{kind}"]:
            assert {name for name, _ in template_fields(text)} <= set(DETECTOR_SLOTS[detector]), text


@BOTH_LOCALES
@pytest.mark.parametrize("detector", DETECTOR_SLOTS)
def test_rn60_the_short_version_has_a_variant_without_the_film(locale: Locale, detector: str):
    # Título pode ter qualquer tamanho: sem essa variante, um filme de nome comprido derrubaria o card
    films = {name for name, value in DETECTOR_SLOTS[detector].items() if value in (LONG_FILM, OTHER_FILM)}

    texts = BANKS[locale].variants[f"findings.{detector}.short"]

    assert any(not films & {name for name, _ in template_fields(text)} for text in texts)


def word_runs(text: str, size: int = 3) -> set[tuple[str, ...]]:
    # Sequências de palavras seguidas, sem atravessar pontuação nem espaço de dado
    pieces = [re.findall(r"[\w']+", piece) for piece in re.split(r"[.,!?*“”()]|\{[^}]*\}", text.lower())]
    return {tuple(words[start : start + size]) for words in pieces for start in range(len(words) - size + 1)}


@BOTH_LOCALES
@pytest.mark.parametrize("detector", DETECTOR_SLOTS)
def test_rn60_the_headline_does_not_repeat_the_text_below_it(locale: Locale, detector: str):
    # O cartaz mostra as duas versões juntas
    variants = BANKS[locale].variants
    below = [text for level in Intensity for text in variants[f"findings.{detector}.{level.value}"]]

    for headline in variants[f"findings.{detector}.short"]:
        for text in below:
            assert not word_runs(headline) & word_runs(text), f"{headline} | {text}"


@BOTH_LOCALES
def test_rn61_the_same_finding_and_fingerprint_give_the_same_text(locale: Locale):
    item = scored("longest_film", DETECTOR_SLOTS["longest_film"], Intensity.STRONG)

    assert render_finding(item, BANKS[locale], "x") == render_finding(item, load_text_bank(locale), "x")


def test_rn67a_a_movement_reaches_the_card_with_its_curated_name():
    generation = WikidataEntity("Q95875016", None, "sixth generation Chinese cinema")
    slots = {**DETECTOR_SLOTS["movement_passport"], "first": generation, "second": generation}
    item = scored("movement_passport", slots, Intensity.STRONG)

    assert "Sexta Geração do cinema chinês" in render_finding(item, BANKS[Locale.PORTUGUESE], "x").text
    assert "China's Sixth Generation" in render_finding(item, BANKS[Locale.ENGLISH], "x").text


@BOTH_LOCALES
def test_an_unknown_detector_fails_loudly(locale: Locale):
    with pytest.raises(TextBankError, match="hidden_treasure"):
        render_finding(scored("hidden_treasure", {}, Intensity.LIGHT), BANKS[locale], "x")
