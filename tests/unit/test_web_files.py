import json
import re
from pathlib import Path

import pytest

from tests.support.contract import contract_differences, contract_example

WEB = Path(__file__).parents[2] / "web"
MODULES = sorted((WEB / "js").rglob("*.js"))
IMPORT = re.compile(r'(?:from|import)\s+"(\.[^"]+)"')
TRANSLATION_KEY = re.compile(r"^(\s+)(\w+):", re.MULTILINE)


@pytest.mark.parametrize("locale", ["pt-BR", "en"])
def test_example_profile_follows_the_contract(locale: str) -> None:
    example = json.loads((WEB / "demo" / f"{locale}.json").read_text(encoding="utf-8"))
    assert example["locale"] == locale
    assert contract_differences(example, contract_example()) == []


@pytest.mark.parametrize("module", MODULES, ids=lambda module: module.relative_to(WEB).as_posix())
def test_module_imports_exist(module: Path) -> None:
    imports = IMPORT.findall(module.read_text(encoding="utf-8"))
    missing = [path for path in imports if not (module.parent / path).resolve().is_file()]
    assert missing == []


def test_both_languages_have_the_same_interface_keys() -> None:
    portuguese, english = (
        [key for _, key in TRANSLATION_KEY.findall((WEB / "js" / "i18n" / name).read_text(encoding="utf-8"))]
        for name in ("pt-BR.js", "en.js")
    )
    assert portuguese == english


def test_every_font_is_served_from_the_site_with_its_license() -> None:
    styles = (WEB / "css" / "fonts.css").read_text(encoding="utf-8")
    addresses = re.findall(r'url\("?([^")]+)"?\)', styles)
    assert addresses
    assert all((WEB / "css" / address).resolve().is_file() for address in addresses)
    assert len(list((WEB / "fonts").glob("OFL-*.txt"))) == len(
        set(re.findall(r"font-family: '([^']+)'", styles))
    )


def test_page_has_nothing_the_content_policy_would_block() -> None:
    # A API manda default-src 'self': estilo e script embutidos não rodariam
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert "<style" not in page
    assert " style=" not in page
    assert all("src=" in tag for tag in re.findall(r"<script[^>]*>", page))
