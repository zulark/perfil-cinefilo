import csv
import io
import zipfile
from collections.abc import Mapping, Sequence

# Colunas da exportação do Letterboxd (a confirmar com um arquivo real, RN-15)
FILM_HEADER = ["Date", "Name", "Year", "Letterboxd URI"]
RATINGS_HEADER = [*FILM_HEADER, "Rating"]
DIARY_HEADER = [*FILM_HEADER, "Rating", "Rewatch", "Tags", "Watched Date"]
REVIEWS_HEADER = [*FILM_HEADER, "Rating", "Rewatch", "Review", "Tags", "Watched Date"]
PROFILE_HEADER = [
    "Date Joined",
    "Username",
    "Given Name",
    "Family Name",
    "Email Address",
    "Location",
    "Website",
    "Bio",
    "Pronoun",
    "Favorite Films",
]

SECRET_EMAIL = "secreto@example.com"
SECRET_NAME = "Nome Secreto"
SECRET_REVIEW = "Uma zona que muda quem entra. SEGREDO-DA-RESENHA"

Row = Sequence[str]


def csv_text(header: Sequence[str], rows: Sequence[Row]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


def sample_rows() -> dict[str, tuple[Sequence[str], list[Row]]]:
    # Pessoa sintética: nenhum dado real
    return {
        "watched.csv": (
            FILM_HEADER,
            [
                ["2024-01-05", "Stalker", "1979", "https://boxd.it/aaa1"],
                ["2024-02-10", "Paris, Texas", "1984", "https://boxd.it/aaa2"],
                ["2024-02-11", "Fear and Desire", "1953", "https://boxd.it/aaa3"],
                ["2024-03-01", "Le Fabuleux Destin d'Amélie Poulain", "2001", "https://boxd.it/aaa4"],
                ["2025-06-01", "Furious 7", "2015", "https://boxd.it/aaa5"],
                ["2025-07-01", "Untitled Short", "", "https://boxd.it/aaa6"],
            ],
        ),
        "ratings.csv": (
            RATINGS_HEADER,
            [
                ["2024-01-05", "Stalker", "1979", "https://boxd.it/aaa1", "5"],
                ["2024-02-10", "Paris, Texas", "1984", "https://boxd.it/aaa2", "4.5"],
                ["2024-02-11", "Fear and Desire", "1953", "https://boxd.it/aaa3", "7"],
                ["2024-03-01", "Le Fabuleux Destin d'Amélie Poulain", "2001", "https://boxd.it/aaa4", "3"],
                ["2025-06-01", "Furious 7", "2015", "https://boxd.it/aaa5", "5"],
            ],
        ),
        "diary.csv": (
            DIARY_HEADER,
            [
                ["2024-01-05", "Stalker", "1979", "https://boxd.it/d1", "5", "", "", "2024-01-05"],
                ["2024-02-10", "Paris, Texas", "1984", "https://boxd.it/d2", "4.5", "", "", "2024-02-10"],
                ["2025-03-01", "Paris, Texas", "1984", "https://boxd.it/d3", "4.5", "Yes", "", "2025-03-01"],
                ["2025-06-01", "Furious 7", "2015", "https://boxd.it/d4", "5", "Yes", "", "2025-06-01"],
                [
                    "2024-03-01",
                    "Le Fabuleux Destin d'Amélie Poulain",
                    "2001",
                    "https://boxd.it/d5",
                    "3",
                    "",
                    "",
                    "",
                ],
            ],
        ),
        "reviews.csv": (
            REVIEWS_HEADER,
            [
                [
                    "2024-01-05",
                    "Stalker",
                    "1979",
                    "https://boxd.it/r1",
                    "5",
                    "",
                    SECRET_REVIEW,
                    "",
                    "2024-01-05",
                ],
            ],
        ),
        "watchlist.csv": (
            FILM_HEADER,
            [
                ["2024-04-01", "Andrei Rublev", "1966", "https://boxd.it/bbb1"],
                ["2024-04-02", "Sátántangó", "1994", "https://boxd.it/bbb2"],
            ],
        ),
        "likes/films.csv": (
            FILM_HEADER,
            [["2024-01-05", "Stalker", "1979", "https://boxd.it/aaa1"]],
        ),
        "profile.csv": (
            PROFILE_HEADER,
            [
                [
                    "2020-01-01",
                    "pessoa_teste",
                    SECRET_NAME,
                    "Sobrenome",
                    SECRET_EMAIL,
                    "Cidade Secreta",
                    "https://example.com",
                    "bio secreta",
                    "",
                    "https://boxd.it/aaa1, https://boxd.it/aaa2, https://boxd.it/zzz9",
                ]
            ],
        ),
    }


def sample_files() -> dict[str, str]:
    files = {path: csv_text(header, rows) for path, (header, rows) in sample_rows().items()}
    files["comments.csv"] = csv_text(["Date", "Content"], [["2024-01-01", "comentário qualquer"]])
    files["deleted/diary.csv"] = csv_text(
        DIARY_HEADER, [["2023-01-01", "Deleted Film", "2000", "https://boxd.it/x", "1", "", "", "2023-01-01"]]
    )
    return files


def build_archive(files: Mapping[str, str | bytes], folder: str | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in files.items():
            name = f"{folder}/{path}" if folder else path
            archive.writestr(name, content.encode("utf-8") if isinstance(content, str) else content)
    return buffer.getvalue()


def sample_archive(folder: str | None = None) -> bytes:
    return build_archive(sample_files(), folder)
