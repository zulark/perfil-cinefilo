from datetime import date

import pytest

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.library import Mode
from perfil_cinefilo.ingest.letterboxd_export import ExportLimits, read_export
from support.letterboxd_export_builder import (
    FILM_HEADER,
    SECRET_EMAIL,
    SECRET_NAME,
    SECRET_REVIEW,
    build_archive,
    csv_text,
    sample_archive,
    sample_files,
)

GENEROUS_LIMITS = ExportLimits(
    max_compressed_bytes=10_000_000, max_uncompressed_bytes=50_000_000, max_entries=100
)


def read(archive: bytes, limits: ExportLimits = GENEROUS_LIMITS):
    return read_export(archive, limits)


def expect_error(archive: bytes, code: ErrorCode, limits: ExportLimits = GENEROUS_LIMITS) -> None:
    with pytest.raises(InputError) as raised:
        read(archive, limits)
    assert raised.value.code is code


def test_reads_every_section_of_the_sample_export():
    library = read(sample_archive())

    assert library.mode is Mode.COMPLETE
    assert library.username == "pessoa_teste"
    assert len(library.watched) == 6
    assert len(library.ratings) == 4
    assert len(library.viewings) == 5
    assert len(library.reviews) == 1
    assert [film.title for film in library.watchlist] == ["Andrei Rublev", "Sátántangó"]
    assert [film.title for film in library.liked] == ["Stalker"]


def test_rn01_reads_export_inside_a_top_folder():
    assert read(sample_archive(folder="letterboxd-pessoa_teste-2026-12-10")) == read(sample_archive())


def test_rn02_ignores_files_outside_the_whitelist():
    library = read(sample_archive())

    assert "Deleted Film" not in repr(library)
    assert "comentário" not in repr(library)


def test_rn03_profile_keeps_only_username_and_favorites():
    text = repr(read(sample_archive()))

    for secret in (SECRET_EMAIL, SECRET_NAME, "Cidade Secreta", "bio secreta", "Sobrenome"):
        assert secret not in text


def test_rn04_review_text_is_reduced_to_its_length():
    library = read(sample_archive())

    assert "SEGREDO-DA-RESENHA" not in repr(library)
    assert library.reviews[0].text_length == len(SECRET_REVIEW)


def test_rn15_favorites_are_resolved_through_the_watched_uri():
    library = read(sample_archive())

    assert [film.title for film in library.favorites] == ["Stalker", "Paris, Texas"]
    assert library.unresolved_favorites == 1


def test_rn81_rejects_archive_above_the_compressed_limit():
    archive = sample_archive()
    limits = ExportLimits(
        max_compressed_bytes=len(archive) - 1, max_uncompressed_bytes=10**9, max_entries=100
    )

    expect_error(archive, ErrorCode.EXPORT_TOO_LARGE, limits)


def test_rn81_rejects_archive_above_the_uncompressed_limit():
    files = sample_files()
    files["watched.csv"] += "x" * 5_000
    limits = ExportLimits(max_compressed_bytes=10**9, max_uncompressed_bytes=4_000, max_entries=100)

    expect_error(build_archive(files), ErrorCode.EXPORT_TOO_LARGE, limits)


def test_rn81_rejects_archive_with_too_many_entries():
    files = sample_files() | {f"lists/list-{number}.csv": "Name\n" for number in range(20)}
    limits = ExportLimits(max_compressed_bytes=10**9, max_uncompressed_bytes=10**9, max_entries=10)

    expect_error(build_archive(files), ErrorCode.EXPORT_TOO_LARGE, limits)


def test_archive_without_watched_csv_is_invalid():
    files = sample_files()
    del files["watched.csv"]

    expect_error(build_archive(files), ErrorCode.EXPORT_INVALID)


def test_watched_csv_without_name_column_is_invalid():
    expect_error(build_archive({"watched.csv": "Title,Year\nStalker,1979\n"}), ErrorCode.EXPORT_INVALID)


def test_bytes_that_are_not_a_zip_are_corrupted():
    expect_error(b"isto nao e um zip", ErrorCode.EXPORT_CORRUPTED)


def test_text_that_is_not_utf8_is_invalid():
    expect_error(
        build_archive({"watched.csv": "Name,Year\nAmélie,2001\n".encode("utf-16")}), ErrorCode.EXPORT_INVALID
    )


def test_ratings_outside_the_star_scale_are_ignored():
    library = read(sample_archive())

    assert "Fear and Desire" not in [rating.film.title for rating in library.ratings]


def test_titles_with_commas_and_accents_survive():
    titles = [film.title for film in read(sample_archive()).watched]

    assert "Paris, Texas" in titles
    assert "Le Fabuleux Destin d'Amélie Poulain" in titles


def test_missing_year_becomes_none():
    films = {film.title: film for film in read(sample_archive()).watched}

    assert films["Untitled Short"].year is None
    assert films["Stalker"].year == 1979


def test_rn26_viewings_keep_the_watched_date_and_rewatch_flag():
    viewings = read(sample_archive()).viewings
    paris_texas = [viewing for viewing in viewings if viewing.film.title == "Paris, Texas"]

    assert [(viewing.watched_on, viewing.rewatch) for viewing in paris_texas] == [
        (date(2024, 2, 10), False),
        (date(2025, 3, 1), True),
    ]


def test_viewing_without_watched_date_keeps_none():
    viewings = read(sample_archive()).viewings
    amelie = next(viewing for viewing in viewings if viewing.film.title.startswith("Le Fabuleux"))

    assert amelie.watched_on is None


def test_empty_watched_csv_gives_an_empty_library():
    library = read(build_archive({"watched.csv": csv_text(FILM_HEADER, [])}))

    assert library.watched == ()
    assert library.username is None
