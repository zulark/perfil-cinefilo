import re
import tomllib
from collections import Counter, defaultdict
from pathlib import Path
from string import Formatter
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).parents[2]
LOCALES_DIRECTORY = PROJECT_ROOT / "src" / "perfil_cinefilo" / "texts" / "locales"
LOCALES = ("pt-BR", "en")

LABEL_KEYS = ("name", "phrase", "short")
REQUIRED_KEYS = {*LABEL_KEYS, "evidence", "guesses"}
MINIMUM_EVIDENCE = 3
MINIMUM_GUESSES = 2
MAXIMUM_SHORT_LENGTH = 34
MAXIMUM_GUESS_LENGTH = 140
EVIDENCE_SLOTS = {"film", "second_film", "count"}
GUESS_SLOTS = {"count"}

# docs/voice.md: o que denuncia texto de máquina
MACHINE_PATTERNS = {
    "pt-BR": (
        r"\bnão (é|era|foi|são|tem) (só )?[^.,;:?!]+[,;:.] (é|era|foi|são|tem)\b",
        r"\bmais do que (um|uma)\b",
        r"[\u2013\u2014]",
        r"\btalvez\b",
        r"\buma espécie de\b",
        r"\btipo de pessoa\b",
        r"\bhá algo\b",
        r"\bcomo se\b",
        r"\brepar(e|a) que\b",
        r"\bno fundo,",
        r"\b(inquietação|encantamento|cumplicidade|universo|camadas|essência|jornada|convite|refúgio)\b",
        r"\bolhar sensível\b",
    ),
    "en": (
        r"\b(isn't|is not|wasn't|aren't) [^.,;:?!]+[,;:.] (it's|it is|it was|they're)\b",
        r"\bnot (just|only)\b",
        r"[\u2013\u2014]",
        r"\bperhaps\b",
        r"\bmaybe\b",
        r"\ba kind of\b",
        r"\b(kind|type|sort) of person\b",
        r"\bthere's something about\b",
        r"\bas if\b",
        r"\bnotice (that|how)\b",
        r"\bdeep down\b",
        r"\b(unease|enchantment|complicity|universe|layers|essence|journey|refuge|tapestry|testament)\b",
    ),
}
# "A, B e C" nos textos curtos, com itens de até três palavras
ITEM = r"[\w'-]+(?: [\w'-]+){0,2}"
TRIO = re.compile(rf"(?:^|[.,;?!] |\b){ITEM}, {ITEM},? (?:e|ou|and|or) {ITEM}(?=[.,;?!]|$)", re.IGNORECASE)
COLON_REVEAL = re.compile(r": [a-zà-ú]")
MAXIMUM_OPENING_SHARE = 0.08
MAXIMUM_COLON_SHARE = 0.03

# Raridade, comparação com outras pessoas, fonte dos dados e julgamento de notas
FORBIDDEN_PATTERNS = {
    "pt-BR": (
        r"\brar[oa]s?\b",
        r"\braridade",
        r"\bobscur",
        r"\bquase ninguém\b",
        r"\bninguém (mais )?(viu|vê|conhece|assistiu)\b",
        r"\bpouca gente\b",
        r"\btem gente que\b",
        r"\bsó você\b",
        r"\bmaioria\b",
        r"\b(os|nos|dos|aos) outros\b",
        r"\boutras pessoas\b",
        r"\bcinéfil",
        r"\bmais (do )?que (ninguém|todo mundo)\b",
        r"\bmédia\b",
        r"\bpercentil",
        r"\bpopulação\b",
        r"\btmdb\b",
        r"\b(sua|suas) notas?\b",
        r"\bnotas? (alta|baixa)s?\b",
        r"\bestrelas?\b",
    ),
    "en": (
        r"\brar(e|ely|er|est|ity)\b",
        r"\bobscur",
        r"\b(almost|hardly|barely) (nobody|no one|anybody|anyone)\b",
        r"\bfew people\b",
        r"\b(nobody|no one|everybody|everyone|anyone) else\b",
        r"\bonly you\b",
        r"\b(most|other|some) (people|viewers)\b",
        r"\bcinephile",
        r"\baverage\b",
        r"\bpercentile",
        r"\bpopulation\b",
        r"\btmdb\b",
        r"\byour ratings?\b",
        r"\b(you|you've) rated\b",
        r"\b(low|high) ratings?\b",
        r"\b(one|two|three|four|five|\d) stars?\b",
    ),
}

# Adjetivos que concordariam com "você" em gênero
GENDERED_ADDRESS = re.compile(
    r"\bvocê\b[^.,;:?!]{0,25}\b(sozinh|cansad|preparad|apaixonad|atent|sentad|acordad|convidad|obcecad"
    r"|fascinad|viciad|nervos|curios|dividid|assustad|encantad|treinad)[oa]\b",
    re.IGNORECASE,
)
# O programa não sabe o gênero do título: artigo ou contração antes dele pode sair errado
ARTICLE_BEFORE_TITLE = re.compile(
    r"\b(o|os|as|no|na|do|da|ao|à|pelo|pela|um|uma|num|numa) \*\{", re.IGNORECASE
)


def read_traits(locale: str) -> dict[str, dict[str, Any]]:
    return tomllib.loads((LOCALES_DIRECTORY / locale / "traits.toml").read_text(encoding="utf-8"))


def configured_traits() -> list[str]:
    return list(tomllib.loads((PROJECT_ROOT / "config" / "traits.toml").read_text(encoding="utf-8")))


def slots(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name is not None}


def every_text(entry: dict[str, Any]) -> list[str]:
    return [*(entry[key] for key in LABEL_KEYS), *entry["evidence"], *entry["guesses"]]


def opening(text: str, words: int) -> str:
    return " ".join(re.findall(r"\w+", text.casefold())[:words])


@pytest.mark.parametrize("locale", LOCALES)
def test_rn67_every_configured_trait_has_texts_in_the_locale(locale: str):
    assert list(read_traits(locale)) == configured_traits()


def test_rn67_both_locales_use_the_same_slots_for_each_trait():
    portuguese = read_traits("pt-BR")
    english = read_traits("en")

    for trait in portuguese:
        used = [set[str]().union(*map(slots, texts[trait]["evidence"])) for texts in (portuguese, english)]
        assert used[0] == used[1], trait


@pytest.mark.parametrize("locale", LOCALES)
def test_every_trait_has_the_required_keys_and_enough_variants(locale: str):
    for trait, entry in read_traits(locale).items():
        assert set(entry) == REQUIRED_KEYS, trait
        assert len(entry["evidence"]) >= MINIMUM_EVIDENCE, trait
        assert len(entry["guesses"]) >= MINIMUM_GUESSES, trait
        assert all(text and text == text.strip() for text in every_text(entry)), trait


@pytest.mark.parametrize("locale", LOCALES)
def test_labels_fit_the_card_and_the_middle_of_a_sentence(locale: str):
    for trait, entry in read_traits(locale).items():
        assert len(entry["short"]) <= MAXIMUM_SHORT_LENGTH, trait
        assert entry["name"][0].isupper(), trait
        assert entry["short"][0].isupper(), trait
        assert not entry["short"].endswith("."), trait
        assert entry["phrase"][0].islower(), trait
        if locale == "pt-BR":
            assert entry["phrase"].split()[0] in {"o", "a", "os", "as"}, trait


@pytest.mark.parametrize("locale", LOCALES)
def test_guesses_are_short_and_work_without_the_count(locale: str):
    for trait, entry in read_traits(locale).items():
        for guess in entry["guesses"]:
            assert len(guess) <= MAXIMUM_GUESS_LENGTH, f"{trait}: {guess}"
            assert slots(guess) <= GUESS_SLOTS, f"{trait}: {guess}"
        # Sem a contagem ainda precisa sobrar um palpite
        assert any(not slots(guess) for guess in entry["guesses"]), trait


@pytest.mark.parametrize("locale", LOCALES)
def test_evidence_uses_only_known_slots_and_one_variant_needs_a_single_film(locale: str):
    for trait, entry in read_traits(locale).items():
        for text in entry["evidence"]:
            assert slots(text) <= EVIDENCE_SLOTS, f"{trait}: {text}"
            # Título sempre em itálico (RN-65), e nenhuma outra marcação solta
            plain = re.sub(r"\*\{(film|second_film)\}\*|\{count\}", "", text)
            assert not set(plain) & set("*{}"), f"{trait}: {text}"
        assert any(slots(text) == {"film"} for text in entry["evidence"]), trait


@pytest.mark.parametrize("locale", LOCALES)
def test_rn60a_rn62_texts_never_compare_the_person_nor_judge_the_ratings(locale: str):
    for trait, entry in read_traits(locale).items():
        for text in every_text(entry):
            for pattern in FORBIDDEN_PATTERNS[locale]:
                assert not re.search(pattern, text, re.IGNORECASE), f"{trait}: {pattern} em {text}"


def test_rn45_portuguese_texts_do_not_assume_a_gender():
    for trait, entry in read_traits("pt-BR").items():
        for text in every_text(entry):
            assert not GENDERED_ADDRESS.search(text), f"{trait}: {text}"
            assert not ARTICLE_BEFORE_TITLE.search(text), f"{trait}: {text}"


@pytest.mark.parametrize("locale", LOCALES)
def test_no_two_evidence_variants_open_with_the_same_four_words(locale: str):
    traits_by_opening: defaultdict[str, list[str]] = defaultdict(list)
    for trait, entry in read_traits(locale).items():
        for text in entry["evidence"]:
            traits_by_opening[opening(text, words=4)].append(trait)

    assert {start: traits for start, traits in traits_by_opening.items() if len(traits) > 1} == {}


@pytest.mark.parametrize("locale", LOCALES)
def test_no_label_or_guess_is_repeated(locale: str):
    entries = read_traits(locale).values()

    for key in LABEL_KEYS:
        labels = [entry[key].casefold() for entry in entries]
        assert len(labels) == len(set(labels)), key
    guesses = [guess.casefold() for entry in entries for guess in entry["guesses"]]
    assert len(guesses) == len(set(guesses))


@pytest.mark.parametrize("locale", LOCALES)
def test_rn62_texts_avoid_what_the_voice_guide_forbids(locale: str):
    for trait, entry in read_traits(locale).items():
        for text in every_text(entry):
            for pattern in MACHINE_PATTERNS[locale]:
                assert not re.search(pattern, text, re.IGNORECASE), f"{trait}: {pattern} em {text}"


@pytest.mark.parametrize("locale", LOCALES)
def test_rn62_short_texts_have_no_trios_nor_revealing_colons(locale: str):
    for trait, entry in read_traits(locale).items():
        for text in (entry["short"], *entry["guesses"]):
            assert not TRIO.search(text), f"{trait}: {text}"
            assert not COLON_REVEAL.search(text), f"{trait}: {text}"


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize("key", ["evidence", "guesses"])
def test_no_opening_becomes_a_formula(locale: str, key: str):
    texts = [text for entry in read_traits(locale).values() for text in entry[key]]
    counts = Counter(opening(text, words=2) for text in texts)

    most_common, count = counts.most_common(1)[0]
    assert count / len(texts) <= MAXIMUM_OPENING_SHARE, f"{most_common}: {count} de {len(texts)}"


@pytest.mark.parametrize("locale", LOCALES)
def test_colons_are_the_exception_in_the_evidence(locale: str):
    texts = [text for entry in read_traits(locale).values() for text in entry["evidence"]]

    assert sum(":" in text for text in texts) / len(texts) <= MAXIMUM_COLON_SHARE
