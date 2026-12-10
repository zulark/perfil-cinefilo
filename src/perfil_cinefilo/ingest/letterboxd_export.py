import csv
import io
import zipfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.library import (
    FilmReference,
    Mode,
    RawLibrary,
    RawRating,
    RawReview,
    RawViewing,
)
from perfil_cinefilo.ingest.parsing import parse_date, parse_rating, parse_year

# RN-02
EXPORT_FILES = frozenset(
    {
        "watched.csv",
        "ratings.csv",
        "diary.csv",
        "reviews.csv",
        "watchlist.csv",
        "likes/films.csv",
        "profile.csv",
    }
)
ANCHOR_FILE = "watched.csv"
# Variações de nome de coluna já vistas entre exportação e importação do Letterboxd
COLUMN_ALIASES = {"WatchedDate": "Watched Date", "LetterboxdURI": "Letterboxd URI"}


@dataclass(frozen=True, slots=True)
class ExportLimits:
    max_compressed_bytes: int
    max_uncompressed_bytes: int
    max_entries: int


def read_export(archive: bytes, limits: ExportLimits) -> RawLibrary:
    # RN-80: tudo em memória, nada vai para o disco
    if len(archive) > limits.max_compressed_bytes:
        raise InputError(ErrorCode.EXPORT_TOO_LARGE)
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zip_file:
            texts = _read_export_files(zip_file, limits)
    except zipfile.BadZipFile as error:
        raise InputError(ErrorCode.EXPORT_CORRUPTED) from error
    if ANCHOR_FILE not in texts:
        raise InputError(ErrorCode.EXPORT_INVALID)

    watched_rows = list(_csv_rows(texts[ANCHOR_FILE]))
    if watched_rows and "Name" not in watched_rows[0]:
        raise InputError(ErrorCode.EXPORT_INVALID)

    watched = _sorted_films(_film_reference(row) for row in watched_rows)
    username, favorite_uris = _read_profile(texts.get("profile.csv"))
    favorites, unresolved_favorites = _resolve_favorites(favorite_uris, watched)

    return RawLibrary(
        mode=Mode.COMPLETE,
        username=username,
        watched=watched,
        ratings=tuple(
            sorted(_read_ratings(texts.get("ratings.csv")), key=lambda rating: rating.film.sort_key())
        ),
        viewings=tuple(sorted(_read_viewings(texts.get("diary.csv")), key=RawViewing.sort_key)),
        reviews=tuple(sorted(_read_reviews(texts.get("reviews.csv")), key=RawReview.sort_key)),
        watchlist=_sorted_films(_film_reference(row) for row in _csv_rows(texts.get("watchlist.csv"))),
        liked=_sorted_films(_film_reference(row) for row in _csv_rows(texts.get("likes/films.csv"))),
        favorites=favorites,
        unresolved_favorites=unresolved_favorites,
    )


def _read_export_files(zip_file: zipfile.ZipFile, limits: ExportLimits) -> dict[str, str]:
    # RN-81: proteção contra zip bomb antes de descompactar qualquer coisa
    entries = [entry for entry in zip_file.infolist() if not entry.is_dir()]
    if len(entries) > limits.max_entries:
        raise InputError(ErrorCode.EXPORT_TOO_LARGE)
    if sum(entry.file_size for entry in entries) > limits.max_uncompressed_bytes:
        raise InputError(ErrorCode.EXPORT_TOO_LARGE)

    base_folder = _base_folder(entries)
    if base_folder is None:
        raise InputError(ErrorCode.EXPORT_INVALID)

    texts: dict[str, str] = {}
    for entry in entries:
        relative_path = _relative_path(entry.filename, base_folder)
        if relative_path not in EXPORT_FILES:
            continue
        with zip_file.open(entry) as export_file:
            content = export_file.read(limits.max_uncompressed_bytes + 1)
        if len(content) > limits.max_uncompressed_bytes:
            raise InputError(ErrorCode.EXPORT_TOO_LARGE)
        try:
            texts[relative_path] = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise InputError(ErrorCode.EXPORT_INVALID) from error
    return texts


def _base_folder(entries: list[zipfile.ZipInfo]) -> PurePosixPath | None:
    # A exportação pode vir na raiz ou dentro de uma pasta; pastas como deleted/ ficam de fora
    anchors = [
        PurePosixPath(entry.filename.replace("\\", "/"))
        for entry in entries
        if PurePosixPath(entry.filename.replace("\\", "/")).name == ANCHOR_FILE
    ]
    if not anchors:
        return None
    return min(anchors, key=lambda anchor: len(anchor.parts)).parent


def _relative_path(filename: str, base_folder: PurePosixPath) -> str | None:
    path = PurePosixPath(filename.replace("\\", "/"))
    if base_folder == PurePosixPath("."):
        return path.as_posix()
    try:
        return path.relative_to(base_folder).as_posix()
    except ValueError:
        return None


def _csv_rows(text: str | None) -> Iterator[dict[str, str]]:
    if not text:
        return
    for row in csv.DictReader(io.StringIO(text, newline="")):
        yield {_canonical_column(key): (value or "").strip() for key, value in row.items() if key is not None}


def _canonical_column(name: str) -> str:
    stripped = name.strip()
    return COLUMN_ALIASES.get(stripped, stripped)


def _film_reference(row: Mapping[str, str]) -> FilmReference | None:
    title = row.get("Name", "")
    if not title:
        return None
    return FilmReference(
        title=title,
        year=parse_year(row.get("Year", "")),
        letterboxd_uri=row.get("Letterboxd URI") or None,
    )


def _sorted_films(films: Iterator[FilmReference | None]) -> tuple[FilmReference, ...]:
    return tuple(sorted((film for film in films if film is not None), key=FilmReference.sort_key))


def _read_ratings(text: str | None) -> Iterator[RawRating]:
    for row in _csv_rows(text):
        film = _film_reference(row)
        rating = parse_rating(row.get("Rating", ""))
        if film is not None and rating is not None:
            yield RawRating(film=film, rating=rating)


def _read_viewings(text: str | None) -> Iterator[RawViewing]:
    for row in _csv_rows(text):
        film = _film_reference(row)
        if film is None:
            continue
        yield RawViewing(
            film=film,
            watched_on=parse_date(row.get("Watched Date", "")),
            rating=parse_rating(row.get("Rating", "")),
            rewatch=row.get("Rewatch", "").casefold() == "yes",
        )


def _read_reviews(text: str | None) -> Iterator[RawReview]:
    # RN-04: do texto da resenha só sobra o tamanho
    for row in _csv_rows(text):
        film = _film_reference(row)
        if film is None:
            continue
        yield RawReview(
            film=film,
            watched_on=parse_date(row.get("Watched Date", "")),
            text_length=len(row.get("Review", "")),
        )


def _read_profile(text: str | None) -> tuple[str | None, tuple[str, ...]]:
    # RN-03: só Username e Favorite Films; o resto da linha é descartado aqui
    for row in _csv_rows(text):
        username = row.get("Username") or None
        favorites = tuple(
            uri.strip() for uri in row.get("Favorite Films", "").split(",") if uri.strip().startswith("http")
        )
        return username, favorites
    return None, ()


def _resolve_favorites(
    favorite_uris: tuple[str, ...], watched: tuple[FilmReference, ...]
) -> tuple[tuple[FilmReference, ...], int]:
    # RN-15: favoritos só trazem link; o par vem do URI de watched.csv
    films_by_uri = {film.letterboxd_uri: film for film in watched if film.letterboxd_uri}
    resolved = tuple(films_by_uri[uri] for uri in favorite_uris if uri in films_by_uri)
    return resolved, len(favorite_uris) - len(resolved)
