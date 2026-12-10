import random

from hypothesis import given, settings
from hypothesis import strategies as strategies

from perfil_cinefilo.ingest.letterboxd_export import ExportLimits, read_export
from support.letterboxd_export_builder import build_archive, csv_text, sample_rows

LIMITS = ExportLimits(max_compressed_bytes=10_000_000, max_uncompressed_bytes=50_000_000, max_entries=100)


def archive_with_rows_shuffled(generator: random.Random) -> bytes:
    files: dict[str, str] = {}
    for path, (header, rows) in sample_rows().items():
        shuffled = list(rows)
        generator.shuffle(shuffled)
        files[path] = csv_text(header, shuffled)
    return build_archive(files)


@settings(max_examples=50, deadline=None)
@given(strategies.randoms(use_true_random=False))
def test_rn91_row_order_does_not_change_the_library(generator: random.Random):
    expected = read_export(
        build_archive({path: csv_text(*content) for path, content in sample_rows().items()}), LIMITS
    )

    assert read_export(archive_with_rows_shuffled(generator), LIMITS) == expected
