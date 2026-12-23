from perfil_cinefilo.domain.portrait import Portrait, Temperament, TemperamentReading
from perfil_cinefilo.texts.bank import TextBank, stable_index
from perfil_cinefilo.texts.grammar import Inflected

HOLLYWOOD = "US"


def ranked_temperaments(portrait: Portrait) -> list[Temperament]:
    # O conflito manda na ordem; fora dele, o nível no radar, com empate resolvido pela ordem do radar
    def height(reading: TemperamentReading) -> float:
        return -reading.level

    ranking = [reading.temperament for reading in sorted(portrait.temperaments, key=height)]
    if portrait.conflict is None:
        return ranking
    leading = [portrait.conflict.first.temperament, portrait.conflict.second.temperament]
    return leading + [temperament for temperament in ranking if temperament not in leading]


def plural_count(name: str, value: int, bank: TextBank) -> dict[str, Inflected]:
    # "1 filmes" nunca sai: com um só, o espaço não existe e sobram as variantes sem número
    return {name: bank.grammar.count(value)} if value > 1 else {}


def temperament_count(temperament: Temperament, portrait: Portrait) -> int:
    return next(
        (reading.film_count for reading in portrait.temperaments if reading.temperament is temperament), 0
    )


def temperaments_text(portrait: Portrait, bank: TextBank) -> str:
    first, second, *_ = ranked_temperaments(portrait)
    lead = plural_count("count", temperament_count(first, portrait), bank)
    texts = [bank.choose(f"temperaments.{first}.lead", portrait.fingerprint, lead)]
    if portrait.absent is not None:
        slots = plural_count("count", temperament_count(portrait.absent, portrait), bank)
        texts.append(bank.choose(f"temperaments.{portrait.absent}.missing", portrait.fingerprint, slots))
    else:
        slots = plural_count("count", temperament_count(second, portrait), bank)
        texts.append(bank.choose(f"temperaments.{second}.second", portrait.fingerprint, slots))
    return " ".join(phrase.text for phrase in texts)


def directors_text(portrait: Portrait, bank: TextBank) -> str | None:
    settings = bank.composition.scenes
    if not portrait.directors or portrait.directors[0].film_count < settings.minimum_director_films:
        return None
    first = portrait.directors[0]
    # Dupla que assina os mesmos filmes não disputa lugar com ela mesma
    others = [person for person in portrait.directors[1:] if person.films != first.films]
    slots = {
        "director": bank.grammar.person(first.person),
        "count": bank.grammar.count(first.film_count),
    }
    if first.films:
        slots["film"] = bank.grammar.film(first.films[0])
    if others:
        slots["second"] = bank.grammar.person(others[0].person)
    if not others or first.film_count >= others[0].film_count * settings.devoted_director_ratio:
        race = "devoted"
    else:
        race = "tied" if first.film_count == others[0].film_count else "circle"
    return bank.choose(f"scenes.directors.{race}", portrait.fingerprint, slots).text


def timeline_text(portrait: Portrait, bank: TextBank) -> str | None:
    timeline = portrait.timeline
    if timeline is None:
        return None
    home_count = sum(item.film_count for item in timeline.decades if item.decade == timeline.home_decade)
    slots = {"decade": bank.grammar.decade(timeline.home_decade)} | plural_count("count", home_count, bank)
    home = f"scenes.decades.{timeline.home_decade}"
    home = home if home in bank.variants else "scenes.decades.other"
    sentences = [bank.choose(home, portrait.fingerprint, slots).text]
    scenes = bank.composition.scenes
    if timeline.span_years >= scenes.long_span_years or timeline.span_years <= scenes.short_span_years:
        slots = {
            "oldest": bank.grammar.film(timeline.oldest),
            "span": bank.grammar.count(timeline.span_years),
        }
        if timeline.oldest.release_year is not None:
            slots["year"] = Inflected(str(timeline.oldest.release_year))
        size = "long" if timeline.span_years >= scenes.long_span_years else "short"
        sentences.append(bank.choose(f"scenes.spans.{size}", portrait.fingerprint, slots).text)
    return " ".join(sentences)


def places_text(portrait: Portrait, bank: TextBank) -> str | None:
    places, scenes = portrait.places, bank.composition.scenes
    if not places.countries:
        return None
    sentences = [_abroad_text(portrait, bank)]
    if places.country_count >= scenes.many_countries or 1 < places.country_count <= scenes.few_countries:
        size = "many" if places.country_count >= scenes.many_countries else "few"
        slots = {"count": bank.grammar.count(places.country_count)}
        sentences.append(bank.choose(f"scenes.country_counts.{size}", portrait.fingerprint, slots).text)
    return " ".join(sentences)


def _abroad_text(portrait: Portrait, bank: TextBank) -> str:
    countries = [country for country in portrait.places.countries if country.code != HOLLYWOOD]
    if not countries:
        return bank.choose("scenes.countries.none", portrait.fingerprint).text
    settings = bank.composition.scenes
    enough = countries[0].film_count * settings.country_minimum_ratio
    choices = [country for country in countries if country.film_count >= enough][: settings.country_choices]
    abroad = choices[stable_index(portrait.fingerprint, "abroad", len(choices))]
    key = f"scenes.countries.{abroad.code}"
    if abroad.film_count < settings.minimum_country_films:
        key = "scenes.countries.brief"
    elif key not in bank.variants:
        key = "scenes.countries.other"
    slots = {"country": bank.grammar.country(abroad.code, bank.country_name(abroad.code))}
    slots |= plural_count("count", abroad.film_count, bank)
    return bank.choose(key, portrait.fingerprint, slots).text
