from dataclasses import replace

from perfil_cinefilo.analysis.movements import MovementRule, inferred_movements, movements_of
from perfil_cinefilo.domain.film import DatedMovement, WikidataEntity
from support.libraries import film

RULE = MovementRule(years_before_start=2, years_after_end=5, open_period_years=10)
NEW_WAVE = WikidataEntity("Q193541", "Nouvelle Vague", "French New Wave")
NEW_HOLLYWOOD = WikidataEntity("Q1059469", "Nova Hollywood", "New Hollywood")
DOGME = WikidataEntity("Q209138", None, "Dogme 95")


def with_director_movement(year: int, movement: DatedMovement, *direct: WikidataEntity):
    return replace(
        film(269, release_date=f"{year}-03-16"), director_movements=(movement,), movements=tuple(direct)
    )


def test_director_movement_applies_inside_the_period_with_tolerance():
    movement = DatedMovement(NEW_WAVE, 1958, 1960)

    assert movements_of(with_director_movement(1960, movement), RULE) == (NEW_WAVE,)
    assert movements_of(with_director_movement(1956, movement), RULE) == (NEW_WAVE,)
    assert movements_of(with_director_movement(1965, movement), RULE) == (NEW_WAVE,)


def test_late_career_films_do_not_inherit_the_movement():
    movement = DatedMovement(NEW_WAVE, 1958, 1960)

    assert movements_of(with_director_movement(2014, movement), RULE) == ()
    assert movements_of(with_director_movement(1955, movement), RULE) == ()


def test_open_movement_uses_a_fixed_window_and_unknown_start_never_applies():
    assert movements_of(with_director_movement(2010, DatedMovement(DOGME, 1995, None)), RULE) == (DOGME,)
    assert movements_of(with_director_movement(2011, DatedMovement(DOGME, 1995, None)), RULE) == ()
    assert movements_of(with_director_movement(2000, DatedMovement(DOGME, None, None)), RULE) == ()


def test_direct_movements_are_kept_and_not_counted_as_inferred():
    subject = with_director_movement(1975, DatedMovement(NEW_HOLLYWOOD, 1960, 1980), NEW_HOLLYWOOD)

    assert movements_of(subject, RULE) == (NEW_HOLLYWOOD,)
    assert inferred_movements(subject, RULE) == ()


def test_movement_country_must_match_when_both_are_known():
    greek = DatedMovement(WikidataEntity("Q5", None, "Greek Weird Wave"), 2009, None, ("GR",))
    british = replace(with_director_movement(2015, greek), countries=("GB", "IE"))
    coproduction = replace(with_director_movement(2015, greek), countries=("GR", "GB"))
    unknown = replace(with_director_movement(2015, greek), countries=())

    assert movements_of(british, RULE) == ()
    assert movements_of(coproduction, RULE) == (greek.entity,)
    assert movements_of(unknown, RULE) == (greek.entity,)
