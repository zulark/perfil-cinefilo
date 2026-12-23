from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.portrait import (
    Conflict,
    ConflictSide,
    Habit,
    PersonPresence,
    Portrait,
    Temperament,
    TraitReading,
)
from perfil_cinefilo.texts.bank import Phrase, TextBank, stable_index
from perfil_cinefilo.texts.composition import Part, Shape
from perfil_cinefilo.texts.grammar import Inflected
from perfil_cinefilo.texts.portrait_text import ConflictText, PortraitText
from perfil_cinefilo.texts.scenes import (
    directors_text,
    places_text,
    plural_count,
    ranked_temperaments,
    temperament_count,
    temperaments_text,
    timeline_text,
)

RADAR_ORDER = tuple(Temperament)


@dataclass(frozen=True, slots=True)
class Fragment:
    # Trecho da leitura e o que ele gasta: filme ou assunto usado aqui não volta em outro parágrafo
    part: Part
    text: str
    films: frozenset[int] = frozenset()
    topics: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class Draft:
    # Formato e tamanho mudam de pessoa para pessoa, para a leitura não ter sempre o mesmo ritmo
    portrait: Portrait
    bank: TextBank
    shape: Shape
    target_words: int
    fragments: tuple[Fragment, ...] = ()

    @property
    def topics(self) -> frozenset[str]:
        return frozenset(topic for fragment in self.fragments for topic in fragment.topics)

    @property
    def word_count(self) -> int:
        return sum(count_words(fragment.text) for fragment in self.fragments)

    def fresh_films(self, films: Iterable[Film]) -> list[Film]:
        used = {movie_id for fragment in self.fragments for movie_id in fragment.films}
        return [film for film in films if film.tmdb_id not in used]

    def choose(self, key: str, slots: dict[str, Inflected] | None = None) -> Phrase:
        return self.bank.choose(key, self.portrait.fingerprint, slots)

    def index(self, key: str, size: int) -> int:
        return stable_index(self.portrait.fingerprint, key, size)

    def add(self, fragment: Fragment | None) -> Draft:
        maximum = self.bank.composition.reading.maximum_words
        if fragment is None or self.word_count + count_words(fragment.text) > maximum:
            return self
        return replace(self, fragments=(*self.fragments, fragment))

    def is_thin(self) -> bool:
        minimum = self.bank.composition.reading.minimum_paragraphs
        return self.word_count < self.target_words or len(self.paragraphs()) < minimum

    def paragraphs(self) -> tuple[str, ...]:
        texts = (
            " ".join(
                fragment.text for part in paragraph for fragment in self.fragments if fragment.part is part
            )
            for paragraph in self.shape
        )
        return tuple(text for text in texts if text)


Step = Callable[[Draft], Fragment | None]


def render_portrait(portrait: Portrait, bank: TextBank) -> PortraitText:
    persona = f"personas.{_persona_key(portrait)}"
    return PortraitText(
        persona=bank.text(f"{persona}.title"),
        tagline=bank.choose(f"{persona}.taglines", portrait.fingerprint).text,
        reading=_reading(portrait, bank),
        verdict=_verdict(portrait, bank),
        conflict=_conflict_text(portrait.conflict, portrait.fingerprint, bank),
        temperaments=temperaments_text(portrait, bank),
        directors=directors_text(portrait, bank),
        timeline=timeline_text(portrait, bank),
        places=places_text(portrait, bank),
    )


def count_words(text: str) -> int:
    return len(text.split())


def _reading(portrait: Portrait, bank: TextBank) -> tuple[str, ...]:
    # O essencial entra por ordem de importância; o resto só entra enquanto couber no tamanho sorteado
    settings = bank.composition.reading
    shape = settings.shapes[stable_index(portrait.fingerprint, "shape", len(settings.shapes))]
    target = settings.target_words[stable_index(portrait.fingerprint, "length", len(settings.target_words))]
    draft = Draft(portrait, bank, shape, target)
    companions = _rotated([_habit, _actor, _decade], draft.index("companions", 3))
    for step in (_tension, _trait_evidence, _aside, _director, _turn):
        draft = draft.add(step(draft))
    for step in (companions[0], _trait_evidence, *companions[1:], _trait_evidence, _undertone, _shelf):
        if draft.is_thin():
            draft = draft.add(step(draft))
    # Retrato quase vazio: sem pessoas nem traços, só as vozes de fundo levam a leitura ao mínimo
    if draft.word_count < min(settings.target_words):
        draft = draft.add(_undertone(draft))
    return draft.paragraphs()


def _tension(draft: Draft) -> Fragment:
    # Os espaços seguem a ordem do radar, não a força: assim o texto sabe qual lado é qual
    portrait, grammar = draft.portrait, draft.bank.grammar
    if portrait.conflict is None:
        only = ranked_temperaments(portrait)[0]
        traits = [reading for reading in portrait.traits if reading.temperament is only]
        films = [film for reading in traits for film in reading.films]
        chosen = {"first": traits[:1]}
    else:
        first, second = _radar_sides(portrait.conflict)
        # Um filme pode pertencer aos dois lados; nesse caso o segundo cede a vez a outro do mesmo gosto
        films = [first.film, second.film, *(film for item in second.traits for film in item.films)]
        chosen = {"first": first.traits[:1], "second": second.traits[:1]}
    cited = dict(zip(("first_film", "second_film"), _distinct(films), strict=False))
    named = {f"{side}_trait": readings[0] for side, readings in chosen.items() if readings}
    leading = sorted(_persona_temperaments(portrait), key=RADAR_ORDER.index)
    slots = {name: grammar.film(film) for name, film in cited.items()}
    for side, temperament in zip(("first", "second"), leading, strict=False):
        slots |= plural_count(f"{side}_count", temperament_count(temperament, portrait), draft.bank)
    slots |= {name: _trait_phrase(reading, draft.bank) for name, reading in named.items()}
    phrase = draft.choose(f"personas.{_persona_key(portrait)}.tensions", slots)
    return Fragment(
        Part.TENSION,
        phrase.text,
        films=frozenset(film.tmdb_id for name, film in cited.items() if name in phrase.slots),
        topics=frozenset(_trait_topic(reading) for name, reading in named.items() if name in phrase.slots),
    )


def _trait_evidence(draft: Draft) -> Fragment | None:
    topics = draft.topics
    fresh = [
        reading
        for reading in draft.portrait.traits
        if _trait_topic(reading) not in topics
        and reading.temperament is not draft.portrait.absent
        and draft.fresh_films(reading.films)
    ]
    if not fresh:
        return None
    # Depois do primeiro traço, um de outro temperamento abre mais o retrato que o vizinho
    reading = next((item for item in fresh if f"evidence.{item.temperament}" not in topics), fresh[0])
    films = draft.fresh_films(reading.films)
    cited = dict(zip(("film", "second_film"), films, strict=False))
    slots = {name: draft.bank.grammar.film(film) for name, film in cited.items()}
    slots |= plural_count("count", reading.film_count, draft.bank)
    phrase = draft.choose(f"traits.{reading.trait}.evidence", slots)
    text = phrase.text
    is_first = not any(topic.startswith("evidence.") for topic in topics)
    if not is_first and f"evidence.{reading.temperament}" not in topics:
        text = f"{draft.choose(f'temperaments.{reading.temperament}.link').text} {text}"
    return Fragment(
        Part.TRAITS,
        text,
        films=frozenset(film.tmdb_id for name, film in cited.items() if name in phrase.slots),
        topics=frozenset({_trait_topic(reading), f"evidence.{reading.temperament}"}),
    )


def _aside(draft: Draft) -> Fragment | None:
    if not any(Part.ASIDE in paragraph for paragraph in draft.shape):
        return None
    leading = ranked_temperaments(draft.portrait)[0]
    return Fragment(Part.ASIDE, draft.choose(f"temperaments.{leading}.aside").text)


def _director(draft: Draft) -> Fragment | None:
    return _person(draft, "director", draft.portrait.directors)


def _actor(draft: Draft) -> Fragment | None:
    return _person(draft, "actor", draft.portrait.credits.cast)


def _person(draft: Draft, role: str, people: Sequence[PersonPresence]) -> Fragment | None:
    if role in draft.topics or not people:
        return None
    presence = people[0]
    if presence.film_count < draft.bank.composition.reading.minimum_person_films:
        return None
    films = draft.fresh_films(presence.films)[:1]
    slots = {
        "person": draft.bank.grammar.person(presence.person),
        "count": draft.bank.grammar.count(presence.film_count),
    }
    if films:
        slots["film"] = draft.bank.grammar.film(films[0])
    phrase = draft.choose(f"reading.{role}", slots)
    cited = frozenset(film.tmdb_id for film in films) if "film" in phrase.slots else frozenset[int]()
    return Fragment(Part.HABITS, phrase.text, films=cited, topics=frozenset({role}))


def _habit(draft: Draft) -> Fragment | None:
    topics = draft.topics
    habit = next(
        (item for item in draft.portrait.habits if item.axis not in topics and _is_sayable(item, draft)), None
    )
    if habit is None:
        return None
    phrase = draft.choose(f"reading.habits.{habit.axis}.{habit.pole}")
    return Fragment(Part.HABITS, phrase.text, topics=frozenset({habit.axis}))


def _is_sayable(habit: Habit, draft: Draft) -> bool:
    portrait, settings = draft.portrait, draft.bank.composition.habits
    if f"reading.habits.{habit.axis}.{habit.pole}" not in draft.bank.variants:
        # Severidade, contramão e garimpo só dariam para dizer comparando ou julgando: não têm texto
        return False
    if habit.axis == "loyalty" and habit.pole == "low":
        # Não dá para dizer que a pessoa não repete diretor logo depois de citar um que ela repete
        return "director" not in draft.topics
    if habit.axis == "era" and portrait.timeline is not None:
        home = portrait.timeline.home_decade
        fits = home < settings.old_home_before if habit.pole == "low" else home >= settings.recent_home_from
        return fits and "decade" not in draft.topics
    leading = {temperament.value for temperament in _persona_temperaments(portrait)}
    return not leading & settings.clashes.get(f"{habit.axis}.{habit.pole}", frozenset())


def _decade(draft: Draft) -> Fragment | None:
    timeline = draft.portrait.timeline
    if timeline is None or draft.topics & {"decade", "era"}:
        return None
    if timeline.home_decade >= draft.bank.composition.reading.common_home_from:
        return None
    phrase = draft.choose("reading.decade", {"decade": draft.bank.grammar.decade(timeline.home_decade)})
    return Fragment(Part.HABITS, phrase.text, topics=frozenset({"decade"}))


def _turn(draft: Draft) -> Fragment | None:
    # O que a pessoa evita fecha a leitura; sem ausência clara, fecha com a voz que corre por baixo
    absent = draft.portrait.absent
    if absent is None:
        return _undertone(draft)
    slots = plural_count("count", temperament_count(absent, draft.portrait), draft.bank)
    phrase = draft.choose(f"temperaments.{absent}.absent", slots)
    return Fragment(Part.TURN, phrase.text, topics=frozenset({f"turn.{absent}"}))


def _undertone(draft: Draft) -> Fragment | None:
    leading, topics = _persona_temperaments(draft.portrait), draft.topics
    candidates = [
        temperament
        for temperament in ranked_temperaments(draft.portrait)
        if temperament not in leading
        and temperament is not draft.portrait.absent
        and f"turn.{temperament}" not in topics
    ]
    if not candidates:
        return None
    unheard = [temperament for temperament in candidates[:2] if f"evidence.{temperament}" not in topics]
    chosen = (unheard or candidates)[0]
    already_turned = any(topic.startswith("turn.") for topic in topics)
    phrase = draft.choose(f"temperaments.{chosen}.undertone")
    part = Part.TRAITS if already_turned else Part.TURN
    return Fragment(part, phrase.text, topics=frozenset({f"turn.{chosen}"}))


def _shelf(draft: Draft) -> Fragment:
    portrait, grammar = draft.portrait, draft.bank.grammar
    slots = {
        "count": grammar.count(portrait.film_count),
        "hours": grammar.count(portrait.total_minutes // 60),
    }
    return Fragment(Part.HABITS, draft.choose("reading.shelf", slots).text, topics=frozenset({"shelf"}))


def _verdict(portrait: Portrait, bank: TextBank) -> str:
    traits = [reading for reading in portrait.traits if reading.temperament is not portrait.absent]
    traits = traits[: bank.composition.reading.verdict_traits]
    if not traits:
        leading = ranked_temperaments(portrait)[0]
        return bank.choose(f"temperaments.{leading}.guesses", portrait.fingerprint).text
    chosen = traits[stable_index(portrait.fingerprint, "verdict", len(traits))]
    slots = plural_count("count", chosen.film_count, bank)
    return bank.choose(f"traits.{chosen.trait}.guesses", portrait.fingerprint, slots).text


def _conflict_text(conflict: Conflict | None, fingerprint: str, bank: TextBank) -> ConflictText | None:
    if conflict is None:
        return None
    first, second = _radar_sides(conflict)
    key = f"personas.pair.{first.temperament}.{second.temperament}.conflict"
    return ConflictText(
        first_label=_side_label(conflict.first, bank),
        second_label=_side_label(conflict.second, bank),
        text=bank.choose(key, fingerprint).text,
    )


def _side_label(side: ConflictSide, bank: TextBank) -> str:
    if side.traits:
        return bank.text(f"traits.{side.traits[0].trait}.short")
    return bank.text(f"temperaments.{side.temperament}.label")


def _persona_key(portrait: Portrait) -> str:
    temperaments = sorted(_persona_temperaments(portrait), key=RADAR_ORDER.index)
    return ".".join(["pair" if len(temperaments) > 1 else "solo", *temperaments])


def _persona_temperaments(portrait: Portrait) -> tuple[Temperament, ...]:
    if portrait.conflict is None:
        return (ranked_temperaments(portrait)[0],)
    return (portrait.conflict.first.temperament, portrait.conflict.second.temperament)


def _radar_sides(conflict: Conflict) -> tuple[ConflictSide, ConflictSide]:
    first, second = conflict.first, conflict.second
    if RADAR_ORDER.index(first.temperament) > RADAR_ORDER.index(second.temperament):
        first, second = second, first
    return first, second


def _trait_phrase(reading: TraitReading, bank: TextBank) -> Inflected:
    return bank.grammar.trait(bank.text(f"traits.{reading.trait}.phrase"))


def _trait_topic(reading: TraitReading) -> str:
    return f"trait.{reading.trait}"


def _distinct(films: Iterable[Film]) -> list[Film]:
    return list({film.tmdb_id: film for film in films}.values())


def _rotated(steps: Sequence[Step], start: int) -> list[Step]:
    return [*steps[start:], *steps[:start]]
