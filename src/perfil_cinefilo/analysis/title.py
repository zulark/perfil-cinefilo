from collections.abc import Sequence
from dataclasses import dataclass

from perfil_cinefilo.analysis.axes import AxisReading, Pole
from perfil_cinefilo.analysis.config import TitleSettings
from perfil_cinefilo.domain.library import Mode


@dataclass(frozen=True, slots=True)
class PoleChoice:
    axis: str
    pole: Pole
    strength: float


@dataclass(frozen=True, slots=True)
class Title:
    # Sem polo = "Sem Rótulo" (RN-43)
    main: PoleChoice | None
    complement: PoleChoice | None


def choose_title(readings: Sequence[AxisReading], settings: TitleSettings, mode: Mode) -> Title:
    order = {reading.axis: position for position, reading in enumerate(readings)}
    candidates = sorted(
        (
            PoleChoice(reading.axis, reading.pole, reading.strength)
            for reading in readings
            if reading.strength is not None
            and reading.pole is not None
            and reading.axis not in settings.excluded_axes[mode]
        ),
        # RN-44: empate segue a ordem fixa dos eixos
        key=lambda choice: (-choice.strength, order[choice.axis]),
    )
    if not candidates or candidates[0].strength < settings.minimum_strength:
        return Title(main=None, complement=None)
    main = candidates[0]
    # RN-42 e RN-40a: o complemento é de outro eixo e não pode repetir a ideia do título
    complement = next(
        (
            choice
            for choice in candidates[1:]
            if choice.strength > 0 and frozenset({main.axis, choice.axis}) not in settings.excluded_pairs
        ),
        None,
    )
    return Title(main=main, complement=complement)
