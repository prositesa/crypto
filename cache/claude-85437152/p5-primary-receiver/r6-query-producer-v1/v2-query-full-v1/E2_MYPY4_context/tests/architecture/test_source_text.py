"""Boundary test: no code file holds UTF-8 text damaged by a Windows code page (rule MOJ-1).

The rule is proven able to fail by ``tests/unit/boundary/test_mojibake_rule.py``. The scan also
proves it read the characters it guards, so a wrong path or an empty glob cannot make it a green
no-op.
"""

import pytest

from tests.architecture.rules.mojibake import scan_mojibake
from tests.architecture.rules.sources import CODE_ROOTS, label_of, python_files

KEYS = "src/trader/config/keys.py"


@pytest.fixture(scope="module")
def code_texts() -> dict[str, str]:
    return {label_of(path): path.read_text(encoding="utf-8") for path in python_files(*CODE_ROOTS)}


def test_no_code_file_holds_text_damaged_by_a_windows_code_page(
    code_texts: dict[str, str],
) -> None:
    findings = sorted(
        finding for label, text in code_texts.items() for finding in scan_mojibake(text, label)
    )
    assert [finding.render() for finding in findings] == []


def test_the_scan_reads_the_characters_it_guards(code_texts: dict[str, str]) -> None:
    # The spec citations, the dashes and the user's Arabic words are really in the scanned text.
    assert "M§" in code_texts[KEYS]
    joined = "".join(code_texts.values())
    assert "—" in joined
    assert "ال" in joined
