from perfil_cinefilo.domain.locale import DEFAULT_LOCALE, Locale

LANGUAGE_PREFIXES = {"pt": Locale.PORTUGUESE, "en": Locale.ENGLISH}


def resolve_locale(preference: str | None) -> Locale:
    # RN-67: aceita "pt-BR", "en" ou um cabeçalho Accept-Language completo
    if not preference:
        return DEFAULT_LOCALE
    candidates: list[tuple[float, int, Locale]] = []
    for position, part in enumerate(preference.split(",")):
        language, _, parameters = part.strip().partition(";")
        locale = LANGUAGE_PREFIXES.get(language.strip().split("-")[0].casefold())
        if locale is None:
            continue
        candidates.append((_quality(parameters), -position, locale))
    if not candidates:
        return DEFAULT_LOCALE
    return max(candidates)[2]


def _quality(parameters: str) -> float:
    for parameter in parameters.split(";"):
        name, _, value = parameter.strip().partition("=")
        if name == "q":
            try:
                return float(value)
            except ValueError:
                return 0.0
    return 1.0
