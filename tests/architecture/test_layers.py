import os
from pathlib import Path

from importlinter.cli import lint_imports

PROJECT_ROOT = Path(__file__).parents[2]


def test_pure_core_does_not_import_io_layers(monkeypatch):
    monkeypatch.chdir(PROJECT_ROOT)

    assert lint_imports(config_filename=os.fspath(PROJECT_ROOT / "pyproject.toml"), no_cache=True) == 0
