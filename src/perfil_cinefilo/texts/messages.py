import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.resources import files
from string import Formatter
from typing import Any

from perfil_cinefilo.domain.errors import InputError
from perfil_cinefilo.domain.locale import Locale


@dataclass(frozen=True, slots=True)
class Messages:
    locale: Locale
    entries: Mapping[str, str]

    def render(self, key: str, **slots: object) -> str:
        return self.entries[key].format_map(slots)

    def render_error(self, error: InputError) -> str:
        return self.render(f"errors.{error.code.value}", **error.details)


def load_messages(locale: Locale) -> Messages:
    # Os arquivos de locale são dados do pacote, lidos uma vez na inicialização
    resource = files("perfil_cinefilo.texts") / "locales" / locale.value / "messages.toml"
    return Messages(locale=locale, entries=_flatten(tomllib.loads(resource.read_text(encoding="utf-8"))))


def placeholders(template: str) -> frozenset[str]:
    return frozenset(field for _, field, _, _ in Formatter().parse(template) if field)


def _flatten(table: Mapping[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in table.items():
        path = f"{prefix}{key}"
        if isinstance(value, Mapping):
            flat.update(_flatten(value, f"{path}."))  # pyright: ignore[reportUnknownArgumentType]
        else:
            flat[path] = _single_text(path, value)
    return flat


def _single_text(path: str, value: object) -> str:
    # str() de uma lista viraria "['…']" sem ninguém notar; variantes ficam no banco de textos
    if not isinstance(value, str):
        raise TypeError(f"{path}: messages.toml só aceita textos simples")
    return value
