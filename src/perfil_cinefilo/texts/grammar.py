from collections.abc import Mapping
from dataclasses import dataclass, field

from perfil_cinefilo.domain.film import Film, Person, WikidataEntity
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.texts.formatting import format_integer

NO_ARTICLE = "none"
WITHOUT_ARTICLE = "bare"
SHORT_DECADES = range(1930, 2000)


@dataclass(frozen=True, slots=True)
class Inflected:
    # {director} dá o nome; {director:de} dá só a preposição já contraída ("do", "da", "de")
    text: str
    forms: Mapping[str, str] = field(default_factory=lambda: {})

    def __str__(self) -> str:
        return self.text

    def __format__(self, form: str) -> str:
        return self.forms[form] if form else self.text

    def supports(self, form: str) -> bool:
        return not form or form in self.forms


@dataclass(frozen=True, slots=True)
class Grammar:
    # RN-63 e RN-68: a versão de cada idioma vem de grammar.toml
    locale: Locale
    contractions: Mapping[str, Mapping[str, str]]
    gender_articles: Mapping[str, str]
    country_articles: Mapping[str, str]
    country_names: Mapping[str, str]
    movement_names: Mapping[str, str]
    number_words: tuple[str, ...]

    def person(self, person: Person) -> Inflected:
        article = self.gender_articles.get(person.gender.value, NO_ARTICLE)
        return Inflected(escape_markup(person.name), self.contractions.get(article, {}))

    def country(self, code: str, name: str) -> Inflected:
        # País fora da tabela fica sem formas: só as variantes neutras servem para ele
        article = self.country_articles.get(code)
        written = self.country_names.get(code, name)
        return (
            Inflected(written) if article is None else Inflected(written, self.contractions.get(article, {}))
        )

    def count(self, value: int) -> Inflected:
        written = (
            self.number_words[value]
            if 0 <= value < len(self.number_words)
            else format_integer(value, self.locale)
        )
        capitalized = written[0].upper() + written[1:]
        return Inflected(format_integer(value, self.locale), {"word": written, "Word": capitalized})

    def film(self, film: Film) -> Inflected:
        return Inflected(escape_markup(film.title(self.locale)))

    def movement(self, entity: WikidataEntity) -> Inflected:
        return Inflected(escape_markup(self.movement_names.get(entity.qid) or entity.label(self.locale)))

    def trait(self, phrase: str) -> Inflected:
        # "os faroestes" cabe em "defender {trait}"; em "tem {trait:bare} aqui" o artigo sobra
        article, _, rest = phrase.partition(" ")
        starts_with_article = article in self.contractions
        return Inflected(phrase, {WITHOUT_ARTICLE: rest if starts_with_article else phrase})

    def decade(self, decade: int) -> Inflected:
        if self.locale is Locale.ENGLISH:
            return Inflected(f"{decade}s")
        # "Anos 20" serviria para dois séculos; de 1930 a 1990 a forma curta não confunde
        short = decade in SHORT_DECADES
        return Inflected(f"anos {decade % 100}" if short else f"anos {decade}")


def escape_markup(text: str) -> str:
    # "M*A*S*H" abriria um itálico no meio do título
    return text.replace("*", "\N{ASTERISK OPERATOR}")
