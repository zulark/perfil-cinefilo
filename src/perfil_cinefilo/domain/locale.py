from enum import StrEnum


class Locale(StrEnum):
    PORTUGUESE = "pt-BR"
    ENGLISH = "en"


DEFAULT_LOCALE = Locale.PORTUGUESE
