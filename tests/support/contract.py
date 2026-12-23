import json
from pathlib import Path
from typing import Any

EXAMPLE_PATH = Path(__file__).parents[1] / "fixtures" / "profile_example.json"

# Seção 9 da arquitetura: só estes campos podem vir null
NULLABLE_BLOCKS = frozenset(
    {
        "conflict",
        "timeline",
        "credits.director",
        "credits.writer",
        "credits.cinematographer",
        "credits.composer",
        "versions.population",
    }
)
NULLABLE_FIELDS = frozenset({"rating", "photo_path", "poster_path", "year"})


def contract_example() -> dict[str, Any]:
    return json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))


def contract_differences(value: Any, example: Any, path: str = "") -> list[str]:
    # Compara chaves e tipos, não valores; lista vazia é aceita, e cada item segue o primeiro do exemplo
    if value is None:
        nullable = path in NULLABLE_BLOCKS or path.rpartition(".")[2] in NULLABLE_FIELDS
        return [] if nullable or example is None else [f"{path}: null não previsto"]
    match example:
        case dict():
            if not isinstance(value, dict):
                return [f"{path}: esperava um objeto"]
            differences = [f"{path}.{key}: chave a mais ou a menos" for key in value.keys() ^ example.keys()]
            for key in value.keys() & example.keys():
                differences += contract_differences(value[key], example[key], f"{path}.{key}".strip("."))
            return differences
        case list():
            if not isinstance(value, list):
                return [f"{path}: esperava uma lista"]
            item_example = example[0] if example else None
            return [
                difference
                for item in value
                if item_example is not None
                for difference in contract_differences(item, item_example, f"{path}[]")
            ]
        case bool():
            return [] if isinstance(value, bool) else [f"{path}: esperava verdadeiro ou falso"]
        case int() | float():
            is_number = isinstance(value, int | float) and not isinstance(value, bool)
            return [] if is_number else [f"{path}: esperava um número"]
        case str():
            return [] if isinstance(value, str) else [f"{path}: esperava um texto"]
        case _:
            return []
