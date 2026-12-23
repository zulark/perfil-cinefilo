from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConflictText:
    # Um rótulo curto por lado e a frase que explica a briga entre eles
    first_label: str
    second_label: str
    text: str


@dataclass(frozen=True, slots=True)
class PortraitText:
    # Marcação aceita nos textos: *título de filme* e **destaque**
    persona: str
    tagline: str
    reading: tuple[str, ...]
    verdict: str
    conflict: ConflictText | None
    temperaments: str
    directors: str | None
    timeline: str | None
    places: str | None
