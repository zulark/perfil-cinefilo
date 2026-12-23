import re
import tomllib
from collections import Counter
from importlib.resources import files
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest

from perfil_cinefilo.domain.film import Gender, Person, WikidataEntity
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.domain.portrait import Temperament
from perfil_cinefilo.texts.bank import (
    BANK_TABLES,
    TextBank,
    TextBankError,
    build_text_bank,
    load_text_bank,
    stable_index,
    template_fields,
)
from perfil_cinefilo.texts.grammar import Inflected
from support.portraits import titled_film

PROJECT_ROOT = Path(__file__).parents[2]
BANKS = {locale: load_text_bank(locale) for locale in Locale}


def small_bank(table: dict[str, Any], locale: Locale = Locale.PORTUGUESE) -> TextBank:
    real = BANKS[locale]
    return build_text_bank(real.messages, {"sample": table}, real.grammar, real.composition)


def test_lists_become_variants_and_strings_become_single_texts():
    bank = small_bank({"title": "Um", "lines": ["a", "b"], "nested": {"line": ["c"]}})

    assert bank.text("sample.title") == "Um"
    assert bank.variants == {"sample.lines": ("a", "b"), "sample.nested.line": ("c",)}


@pytest.mark.parametrize("value", [3, [], ["a", 1], [["a"]]])
def test_a_table_with_something_other_than_text_is_refused(value: object):
    with pytest.raises(TypeError):
        small_bank({"line": value})


def test_rn61_the_same_fingerprint_always_gets_the_same_variant():
    bank = small_bank({"line": [f"variante {index}" for index in range(8)]})

    chosen = {bank.choose("sample.line", "impressao").text for _ in range(5)}

    assert len(chosen) == 1


def test_rn61_the_choice_does_not_depend_on_the_process():
    # Valor fixo: quebra se alguém trocar o SHA-256 por hash(), que muda a cada execução
    assert [stable_index("impressao", key, 7) for key in ("a", "b", "c")] == [1, 5, 4]


def test_rn61_different_fingerprints_spread_over_the_variants():
    bank = small_bank({"line": [f"variante {index}" for index in range(4)]})

    chosen = {bank.choose("sample.line", f"pessoa {index}").text for index in range(60)}

    assert len(chosen) == 4


def test_rn61a_only_variants_whose_slots_are_available_are_drawn():
    bank = small_bank({"line": ["com {film}", "sem nada", "com {film} e {year}"]})
    slots = {"film": Inflected("Alien")}

    texts = {bank.choose("sample.line", str(index), slots).text for index in range(40)}

    assert texts == {"com Alien", "sem nada"}


def test_the_phrase_tells_which_slots_were_used():
    bank = small_bank({"line": ["só {film}"]})

    phrase = bank.choose("sample.line", "x", {"film": Inflected("Alien"), "year": Inflected("1979")})

    assert phrase.slots == {"film"}


def test_a_missing_slot_or_key_fails_loudly():
    bank = small_bank({"line": ["precisa de {film}"]})

    with pytest.raises(TextBankError, match=r"sample\.line"):
        bank.choose("sample.line", "x")
    with pytest.raises(TextBankError, match=r"sample\.other"):
        bank.choose("sample.other", "x")
    with pytest.raises(TextBankError, match=r"sample\.title"):
        bank.text("sample.title")


def test_a_limit_leaves_out_the_variants_that_do_not_fit():
    bank = small_bank({"line": ["{film} visto de novo", "curta"]})
    slots = {"film": Inflected("Um título comprido demais")}

    assert {bank.choose("sample.line", str(index), slots, limit=10).text for index in range(20)} == {"curta"}


@pytest.mark.parametrize(
    ("gender", "expected"),
    [
        (Gender.MALE, "filmes do Alguém"),
        (Gender.FEMALE, "filmes da Alguém"),
        (Gender.UNKNOWN, "filmes de Alguém"),
        (Gender.NON_BINARY, "filmes de Alguém"),
    ],
)
def test_rn63_people_take_the_article_of_their_gender(gender: Gender, expected: str):
    person = BANKS[Locale.PORTUGUESE].grammar.person(Person(1, "Alguém", gender))

    assert f"filmes {person:de} {person}" == expected


@pytest.mark.parametrize(
    ("code", "expected"),
    [("JP", "do Japão"), ("FR", "da França"), ("PT", "de Portugal"), ("US", "dos Estados Unidos")],
)
def test_rn63_countries_contract_with_the_preposition(code: str, expected: str):
    bank = BANKS[Locale.PORTUGUESE]
    country = bank.grammar.country(code, bank.country_name(code))

    assert f"{country:de} {country}" == expected


def test_rn63_a_country_without_a_known_article_only_fits_neutral_sentences():
    bank = small_bank({"line": ["um filme {country:de} {country}", "destino: {country}"]})
    country = bank.grammar.country("VU", bank.country_name("VU"))

    texts = {bank.choose("sample.line", str(index), {"country": country}).text for index in range(20)}

    assert texts == {"destino: Vanuatu"}


def test_a_country_code_without_a_name_is_shown_as_it_is():
    bank = load_text_bank(Locale.PORTUGUESE)
    assert bank.country_name("XH") == "XH"


def test_rn63_a_trait_can_lose_its_article():
    phrase = BANKS[Locale.PORTUGUESE].grammar.trait("os faroestes")
    english = BANKS[Locale.ENGLISH].grammar.trait("westerns")

    assert f"defender {phrase}, tem {phrase:bare} aqui" == "defender os faroestes, tem faroestes aqui"
    assert f"{english} {english:bare}" == "westerns westerns"


def test_rn68_countries_carry_the_article_inside_an_english_sentence():
    bank = BANKS[Locale.ENGLISH]

    assert str(bank.grammar.country("NL", bank.country_name("NL"))) == "the Netherlands"
    assert str(bank.grammar.country("JP", bank.country_name("JP"))) == "Japan"


def test_rn67a_movements_have_curated_names_in_both_locales():
    sixth_generation = WikidataEntity("Q95875016", None, "sixth generation Chinese cinema")
    unknown = WikidataEntity("Q1", None, "Some Wave")
    portuguese, english = BANKS[Locale.PORTUGUESE].grammar, BANKS[Locale.ENGLISH].grammar

    assert str(portuguese.movement(sixth_generation)) == "Sexta Geração do cinema chinês"
    assert str(english.movement(sixth_generation)) == "China's Sixth Generation"
    assert str(portuguese.movement(unknown)) == str(english.movement(unknown)) == "Some Wave"
    assert portuguese.movement_names.keys() == english.movement_names.keys()
    assert all([*portuguese.movement_names.values(), *english.movement_names.values()])


def test_decades_are_never_ambiguous():
    grammar = BANKS[Locale.PORTUGUESE].grammar

    assert [str(grammar.decade(decade)) for decade in (1920, 1980, 2000, 2020)] == [
        "anos 1920",
        "anos 80",
        "anos 2000",
        "anos 2020",
    ]
    assert str(BANKS[Locale.ENGLISH].grammar.decade(1980)) == "1980s"


def test_a_title_with_asterisks_does_not_open_an_italic():
    assert "*" not in str(BANKS[Locale.ENGLISH].grammar.film(titled_film(1, "M*A*S*H")))


# Daqui para baixo, o conteúdo dos bancos


def every_template(bank: TextBank) -> list[tuple[str, str]]:
    single = [(key, text) for key, text in bank.entries.items()]
    return single + [(key, text) for key, texts in bank.variants.items() for text in texts]


def test_rn67_both_locales_have_the_same_texts_and_slots():
    portuguese, english = BANKS[Locale.PORTUGUESE], BANKS[Locale.ENGLISH]

    assert portuguese.entries.keys() == english.entries.keys()
    assert portuguese.variants.keys() == english.variants.keys()
    for key in portuguese.variants:
        slots = [
            {name for text in bank.variants[key] for name, _ in template_fields(text)}
            for bank in (portuguese, english)
        ]
        assert slots[0] == slots[1], key


@pytest.mark.parametrize("locale", list(Locale))
def test_every_slot_form_exists_in_the_grammar_of_the_locale(locale: Locale):
    # Forma desconhecida nunca seria sorteada: a variante morreria calada
    forms = {form for contraction in BANKS[locale].grammar.contractions.values() for form in contraction}

    for key, text in every_template(BANKS[locale]):
        for _, form in template_fields(text):
            assert form in forms | {"", "word", "Word", "bare"}, f"{key}: {text}"


@pytest.mark.parametrize("locale", list(Locale))
def test_rn69_every_pair_of_temperaments_has_a_persona(locale: Locale):
    bank = BANKS[locale]
    keys = [f"pair.{first}.{second}" for first, second in combinations(Temperament, 2)]
    assert len(keys) == 55
    for key in keys + [f"solo.{temperament}" for temperament in Temperament]:
        assert len(bank.text(f"personas.{key}.title")) <= 28, key
        taglines = bank.variants[f"personas.{key}.taglines"]
        assert len(taglines) >= 2 and all(len(tagline) <= 110 for tagline in taglines), key
        assert len(bank.variants[f"personas.{key}.tensions"]) >= 2, key
    for key in keys:
        assert len(bank.variants[f"personas.{key}.conflict"]) >= 2, key


@pytest.mark.parametrize("locale", list(Locale))
def test_rn69_persona_titles_are_not_repeated(locale: Locale):
    titles = [
        text for key, text in BANKS[locale].entries.items() if re.fullmatch(r"personas\..*\.title", key)
    ]

    assert len(titles) == len({title.casefold() for title in titles}) == 66


@pytest.mark.parametrize("locale", list(Locale))
def test_every_temperament_has_its_texts(locale: Locale):
    bank = BANKS[locale]
    for temperament in Temperament:
        prefix = f"temperaments.{temperament}"
        assert bank.temperament_name(temperament)
        assert len(bank.text(f"{prefix}.label")) <= 34
        for kind in ("lead", "second", "missing", "link", "aside", "undertone", "absent", "guesses"):
            assert len(bank.variants[f"{prefix}.{kind}"]) >= 2, f"{prefix}.{kind}"
        assert all(len(guess) <= 140 for guess in bank.variants[f"{prefix}.guesses"])


@pytest.mark.parametrize("locale", list(Locale))
def test_every_list_of_variants_offers_a_choice(locale: Locale):
    for key, texts in BANKS[locale].variants.items():
        assert len(texts) >= 2, key
        assert len(set(texts)) == len(texts), key


FORBIDDEN = {
    # Comparação, raridade, população, juízo sobre as notas, saúde mental e frase de coach
    Locale.PORTUGUESE: (
        r"tmdb|percentil|popula[cç][aã]o|m[eé]dia d[aeo]s? (pessoas|usu[aá]rios|cin[eé]filos)"
        r"|quase ningu[eé]m|\bs[oó] voc[eê]\b|ningu[eé]m mais |a maioria|poucas pessoas|\brar[oa]s?\b"
        r"|raridade|outras pessoas"
        r"|nota baixa|notas baixas|nota alta|notas altas|gener[oa]s[oa] (com|nas) (as )?notas"
        r"|depress|ansiedade|trauma|terapia|terapeuta|psic[oó]logo|del[ií]rio|\blouc[oa]"
        r"|jornada|acredite em voc[eê]|saia da zona|!"
    ),
    Locale.ENGLISH: (
        r"tmdb|percentile|\bpopulation\b|most people|few people|hardly anyone|almost nobody"
        r"|nobody else|only you\b|than (other|most)|other users|\brare(ly seen)?\b|rarity"
        r"|low ratings?|high ratings?|harsh rat|generous rat"
        r"|depress|anxiety|trauma|therap|psychologist|\binsane\b|\bcrazy\b"
        r"|journey|believe in yourself|comfort zone|!"
    ),
}


@pytest.mark.parametrize("locale", list(Locale))
def test_rn62_no_text_compares_judges_or_mentions_the_source(locale: Locale):
    pattern = re.compile(FORBIDDEN[locale], re.IGNORECASE)

    hits = [f"{key}: {text}" for key, text in every_template(BANKS[locale]) if pattern.search(text)]

    assert hits == []


@pytest.mark.parametrize("locale", list(Locale))
def test_markup_is_balanced_and_film_slots_are_always_in_italics(locale: Locale):
    film_slots = {"film", "first_film", "second_film", "oldest", "highbrow", "lowbrow"}
    for key, text in every_template(BANKS[locale]):
        assert text.replace("**", "").count("*") % 2 == 0 and text.count("**") % 2 == 0, f"{key}: {text}"
        for name in film_slots & {name for name, _ in template_fields(text)}:
            assert text.count(f"*{{{name}}}*") == text.count(f"{{{name}}}"), f"{key}: {text}"


def test_rn63_a_trait_phrase_never_follows_a_preposition_that_would_contract():
    # "os slashers" já traz o artigo: "de {trait}" sairia "de os slashers"
    pattern = re.compile(
        r"\b(de|em|a|por|pelo|pela|do|da|no|na|dos|das|nos|nas|num|numa|pra|pro|pras|pros|o|os|as)"
        r" \{(first_|second_)?trait\}",
        re.IGNORECASE,
    )

    hits = [text for _, text in every_template(BANKS[Locale.PORTUGUESE]) if pattern.search(text)]

    assert hits == []


def test_rn63_no_adjective_agrees_with_a_trait_phrase():
    # "os faroestes" e "as distopias" passam pelo mesmo espaço: "juntos" erraria em metade dos casos
    agreeing = r"(junt|misturad|sentad|espalhad|escondid|empilhad|repetid)[oa]s?"
    trait = r"\{(first_|second_)?trait(:bare)?\}"
    pattern = re.compile(
        rf"{trait} (são |é |tão |tá )?{agreeing}\b(?! com\b)|\bculpad[oa]s? (são|é) {trait}", re.IGNORECASE
    )

    hits = [text for _, text in every_template(BANKS[Locale.PORTUGUESE]) if pattern.search(text)]

    assert hits == []


@pytest.mark.parametrize("locale", list(Locale))
def test_rn63_a_single_trait_is_never_the_subject_of_a_verb(locale: Locale):
    # Muitos traços são plurais: "aparece faroestes". Dois juntos levam plural e passam
    trait = r"\{(first_|second_)?trait(:bare)?\}"
    before, after = SINGULAR_VERBS[locale]
    pattern = re.compile(
        rf"\b({before}) {trait}|(?<! e )(?<! com )(?<! and ){trait} ({after})\b", re.IGNORECASE
    )

    hits = [text for _, text in every_template(BANKS[locale]) if pattern.search(text)]

    assert hits == []


@pytest.mark.parametrize("locale", list(Locale))
def test_lower_case_slots_never_open_a_sentence(locale: Locale):
    pattern = re.compile(r"(^|[.!?…] |[.!?…]” )(\*\*)?\{((first_|second_)?trait|decade)\}")

    hits = [text for _, text in every_template(BANKS[locale]) if pattern.search(text)]

    assert hits == []


# docs/voice.md: o que denuncia texto de máquina. Os traços têm a mesma checagem em test_trait_texts.py

# Verbo no singular antes e depois do espaço do traço
SINGULAR_VERBS = {
    Locale.PORTUGUESE: (
        "aparece|apareceu|chega|chegou|surge|vem|veio|volta|entra|some|existe|falta|sobra",
        "é|era|foi|tem|tá|vai|vem|aparece|fica|faz|entra|ganha|manda|mora|acontece|chega|some",
    ),
    Locale.ENGLISH: (
        "comes|came|goes|there's|there is|there was|here's",
        "is|was|has|comes|goes|moves|shows|gets|takes|makes|does|isn't|wasn't|doesn't",
    ),
}
MACHINE_PATTERNS = {
    Locale.PORTUGUESE: (
        r"\bnão (é|era|foi|são) (só )?[^.!?]{1,60}[,.;:] (mas )?(é|era|foi|são)\b",
        r"\bmais do que um",
        r"\bmenos [^.,]{1,30} e mais\b",
        r"[\u2013\u2014]",
        r"\btalvez\b",
        r"\buma espécie de\b",
        r"\btipo de pessoa\b",
        r"\bhá algo\b",
        r"(?<!conta de )\bcomo se\b",
        r"\brepar(e|a) (que|no|na)\b",
        r"\bno fundo,",
        r"\b(cumplicidade|camadas|essência|convite|refúgio)\b|\bolhar sensível\b",
        r"\bcê\b",
    ),
    Locale.ENGLISH: (
        r"\b(isn't|is not|wasn't|aren't) [^.!?]{1,60}[,.;:] (it's|it is|it was|they're)\b",
        r"\bnot (just|only)\b",
        r"[\u2013\u2014]",
        r"\b(perhaps|maybe)\b",
        # "São 10 filmes" ao pé da letra
        r"\bit's (been |happened |worked )?\{(\w+_)?(count|hours)\b",
        r"\ba kind of\b",
        r"\b(kind|type|sort) of person\b",
        r"\bthere's something about\b",
        r"\bas if\b",
        r"\bnotice (that|how)\b",
        r"\bdeep down\b",
        r"\b(unease|complicity|layers|essence|refuge|tapestry|testament)\b",
    ),
}
# "A, B e C" com itens de até três palavras
ITEM = r"[\w'-]+(?: [\w'-]+){0,2}"
TRIO = re.compile(rf"(?:^|[.,;?] |\b){ITEM}, {ITEM},? (?:e|ou|and|or) {ITEM}(?=[.,;?]|$)", re.IGNORECASE)
SHORT_TEXTS = (
    "title",
    "taglines",
    "conflict",
    "label",
    "guesses",
    "short",
    "lead",
    "second",
    "missing",
    "aside",
)
MAXIMUM_OPENING_SHARE = 0.08
# Concordariam com "você" em gênero
GENDERED_ADDRESS = re.compile(
    r"\bvocê\b[^.,;:?]{0,25}\b(sozinh|cansad|preparad|apaixonad|atent|sentad|acordad|convidad|obcecad"
    r"|fascinad|viciad|nervos|curios|dividid|assustad|encantad|treinad|pront|parad|quiet)[oa]\b",
    re.IGNORECASE,
)
# O programa não sabe o gênero do título: artigo ou contração antes dele pode sair errado
ARTICLE_BEFORE_TITLE = re.compile(r"\b(o|os|as|no|na|do|da|ao|pelo|pela|um|uma|num|numa) \*\{", re.IGNORECASE)


def own_templates(locale: Locale) -> list[tuple[str, str]]:
    return [(key, text) for key, text in every_template(BANKS[locale]) if not key.startswith("traits.")]


@pytest.mark.parametrize("locale", list(Locale))
def test_rn62a_no_text_uses_the_patterns_that_sound_like_a_machine(locale: Locale):
    pattern = re.compile("|".join(MACHINE_PATTERNS[locale]), re.IGNORECASE)

    hits = [f"{key}: {text}" for key, text in own_templates(locale) if pattern.search(text)]

    assert hits == []


@pytest.mark.parametrize("locale", list(Locale))
def test_short_texts_never_list_three_things(locale: Locale):
    short = [(key, text) for key, text in own_templates(locale) if key.rsplit(".", 1)[1] in SHORT_TEXTS]

    assert [f"{key}: {text}" for key, text in short if TRIO.search(text)] == []


@pytest.mark.parametrize("locale", list(Locale))
def test_a_colon_never_announces_the_joke(locale: Locale):
    # Título de persona pode ter; frase, não. A forma do espaço ("{person:de}") não conta
    sentences = [text for key, text in own_templates(locale) if not key.endswith((".title", ".name"))]

    assert [text for text in sentences if ": " in text] == []


@pytest.mark.parametrize("locale", list(Locale))
@pytest.mark.parametrize("kind", ["taglines", "tensions", "conflict", "absent", "guesses"])
def test_rn62a_texts_of_the_same_kind_do_not_open_alike(locale: Locale, kind: str):
    texts = [text for key, text in own_templates(locale) if key.endswith(f".{kind}")]
    openings = Counter(" ".join(re.findall(r"[\w{}*']+", text.casefold())[:2]) for text in texts)

    opening, count = openings.most_common(1)[0]

    assert count <= max(2, len(texts) * MAXIMUM_OPENING_SHARE), opening


def test_rn63_the_person_is_never_addressed_in_a_gender():
    hits = [text for _, text in own_templates(Locale.PORTUGUESE) if GENDERED_ADDRESS.search(text)]

    assert hits == []


def test_a_title_never_follows_an_article():
    hits = [text for _, text in own_templates(Locale.PORTUGUESE) if ARTICLE_BEFORE_TITLE.search(text)]

    assert hits == []


def test_the_habits_that_can_be_told_have_texts_for_both_poles():
    config = tomllib.loads((PROJECT_ROOT / "config" / "analysis.toml").read_text(encoding="utf-8"))
    told = set(config["axes"]) - set(config["portrait"]["habits"]["excluded_axes"])
    for bank in BANKS.values():
        keys = {
            key.removeprefix("reading.habits.") for key in bank.variants if key.startswith("reading.habits.")
        }
        assert keys == {f"{axis}.{pole}" for axis in told for pole in ("low", "high")}


def test_bank_tables_are_all_package_files():
    for locale in Locale:
        folder = files("perfil_cinefilo.texts") / "locales" / locale.value
        for name in BANK_TABLES:
            assert tomllib.loads((folder / f"{name}.toml").read_text(encoding="utf-8"))
