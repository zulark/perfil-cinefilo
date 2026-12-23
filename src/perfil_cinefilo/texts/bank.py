import hashlib
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from importlib.resources import files
from string import Formatter
from typing import Any, cast

from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.domain.portrait import Temperament
from perfil_cinefilo.texts.composition import Composition, composition_from_table
from perfil_cinefilo.texts.grammar import Grammar, Inflected
from perfil_cinefilo.texts.messages import Messages, load_messages

BANK_TABLES = ("findings", "personas", "reading", "scenes", "temperaments", "traits")

Slots = Mapping[str, Inflected]


class TextBankError(LookupError):
    pass


@dataclass(frozen=True, slots=True)
class Phrase:
    # Texto pronto e os espaços que a variante escolhida usou de fato
    text: str
    slots: frozenset[str]


@dataclass(frozen=True, slots=True)
class TextBank:
    messages: Messages
    entries: Mapping[str, str]
    variants: Mapping[str, tuple[str, ...]]
    grammar: Grammar
    composition: Composition

    @property
    def locale(self) -> Locale:
        return self.messages.locale

    def text(self, key: str) -> str:
        if key not in self.entries:
            raise TextBankError(f"{self.locale.value}: falta o texto {key}")
        return self.entries[key]

    def choose(
        self, key: str, fingerprint: str, slots: Slots | None = None, limit: int | None = None
    ) -> Phrase:
        # RN-61: o sorteio só entra nas variantes que os dados desta pessoa conseguem preencher
        available = slots or {}
        if key not in self.variants:
            raise TextBankError(f"{self.locale.value}: faltam as variantes de {key}")
        rendered = [
            Phrase(variant.format_map(available), frozenset(name for name, _ in template_fields(variant)))
            for variant in self.variants[key]
            if _can_fill(variant, available)
        ]
        fitting = [phrase for phrase in rendered if limit is None or len(phrase.text) <= limit]
        if not fitting:
            raise TextBankError(f"{self.locale.value}: {key} sem variante para {sorted(available)}")
        return fitting[stable_index(fingerprint, key, len(fitting))]

    def trait_name(self, trait: str) -> str:
        return self.text(f"traits.{trait}.name")

    def temperament_name(self, temperament: Temperament) -> str:
        return self.text(f"temperaments.{temperament.value}.name")

    def country_name(self, code: str) -> str:
        # O TMDB às vezes troca o país pelo código do idioma; um código sem nome não pode derrubar a análise
        return self.messages.entries.get(f"countries.{code}", code)


def stable_index(fingerprint: str, key: str, size: int) -> int:
    # hash() muda a cada processo; o SHA-256 não
    digest = hashlib.sha256(f"{fingerprint}:{key}".encode()).digest()
    return int.from_bytes(digest[:8]) % size


def template_fields(template: str) -> Iterable[tuple[str, str]]:
    return [(name, form or "") for _, name, form, _ in Formatter().parse(template) if name]


def build_text_bank(
    messages: Messages, tables: Mapping[str, Mapping[str, Any]], grammar: Grammar, composition: Composition
) -> TextBank:
    entries: dict[str, str] = {}
    variants: dict[str, tuple[str, ...]] = {}
    for name, table in tables.items():
        _collect(table, name, entries, variants)
    return TextBank(messages, entries, variants, grammar, composition)


def load_text_bank(locale: Locale) -> TextBank:
    # Lido uma vez na inicialização, como as mensagens
    return build_text_bank(
        load_messages(locale),
        {name: _read_table(f"locales/{locale.value}/{name}.toml") for name in BANK_TABLES},
        grammar_from_table(locale, _read_table(f"locales/{locale.value}/grammar.toml")),
        composition_from_table(_read_table("composition.toml")),
    )


def grammar_from_table(locale: Locale, table: Mapping[str, Any]) -> Grammar:
    return Grammar(
        locale=locale,
        contractions=table["contractions"],
        gender_articles=table["gender_articles"],
        country_articles=table["country_articles"],
        country_names=table["country_names"],
        movement_names=table["movement_names"],
        number_words=tuple(table["number_words"]),
    )


def _read_table(path: str) -> dict[str, Any]:
    resource = files("perfil_cinefilo.texts").joinpath(path)
    return tomllib.loads(resource.read_text(encoding="utf-8"))


def _can_fill(template: str, slots: Slots) -> bool:
    return all(name in slots and slots[name].supports(form) for name, form in template_fields(template))


def _collect(
    table: Mapping[str, Any], prefix: str, entries: dict[str, str], variants: dict[str, tuple[str, ...]]
) -> None:
    for key, value in table.items():
        path = f"{prefix}.{key}"
        match value:
            case Mapping():
                _collect(cast(Mapping[str, Any], value), path, entries, variants)
            case str():
                entries[path] = value
            case list():
                variants[path] = _text_list(path, cast(list[Any], value))
            case _:
                raise TypeError(f"{path}: esperava texto ou lista de textos")


def _text_list(path: str, values: list[Any]) -> tuple[str, ...]:
    if not values or not all(isinstance(value, str) for value in values):
        raise TypeError(f"{path}: esperava uma lista de textos")
    return tuple(values)
