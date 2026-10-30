"""MOJ-1 flags UTF-8 text that was read as cp1256 or cp1252 and saved again, and nothing else."""

import pytest

from tests.architecture.rules.mojibake import CODEPAGES, DAMAGED, GUARDED, scan_mojibake
from tests.architecture.rules.sources import rules_of

# Main's line of src/trader/config/keys.py and the line commit 720537345 wrote in its place.
_REST = "84: twenty phases. A user cannot make the lock stricter than the roadmap is long.\n"
ORIGINAL = "# M§" + _REST
DAMAGED_LINE = "# M\u0622\u00a7" + _REST
# The right double quotation mark is E2 80 9D in UTF-8, and 9D is not a cp1252 character.
UNDECODABLE = ("\u201d", "cp1252")
ROUND_TRIPS = [
    (character, codepage)
    for character in GUARDED
    for codepage in CODEPAGES
    if (character, codepage) != UNDECODABLE
]

CLEAN: list[tuple[str, str]] = [
    ("main's citation", ORIGINAL),
    ("every guarded character as written", f"x = '{GUARDED}'\n"),
    ("the user's Arabic words", "# «ادخلو جوا ذواكر بعض»\n"),
    ("Arabic with its comma and question mark", "# نعم، كمل؟ والله؛ تمام\n"),
    ("a euro amount", "x = '€5'\n"),
    ("accented Latin", "x = 'naïve café Ä Ö'\n"),
    ("Chinese exchange name", "x = '币安'\n"),
    ("Cyrillic", "x = 'ключ'\n"),
    ("plain ASCII", "x = 1  # A-Z, 0-9\n"),
]


def damaged(text: str, codepage: str) -> str:
    """``text`` as a tool that reads UTF-8 with ``codepage`` leaves it."""
    return text.encode("utf-8").decode(codepage)


def test_the_pr31_line_is_main_s_line_read_as_cp1256_and_is_flagged() -> None:
    assert damaged(ORIGINAL, "cp1256") == DAMAGED_LINE
    findings = scan_mojibake(DAMAGED_LINE, "src/trader/config/keys.py")
    assert [(f.path, f.line, f.rule) for f in findings] == [
        ("src/trader/config/keys.py", 1, "MOJ-1")
    ]
    assert "U+00A7 SECTION SIGN read as cp1256" in findings[0].detail


def test_every_decodable_round_trip_is_a_damaged_form_and_the_one_gap_is_real() -> None:
    assert {damaged(character, codepage) for character, codepage in ROUND_TRIPS} == set(DAMAGED)
    with pytest.raises(UnicodeDecodeError):
        damaged(*UNDECODABLE)


@pytest.mark.parametrize(
    ("character", "codepage"), ROUND_TRIPS, ids=[f"U+{ord(c):04X}-{p}" for c, p in ROUND_TRIPS]
)
def test_a_guarded_character_read_as_a_code_page_is_flagged(character: str, codepage: str) -> None:
    line = damaged(f"x = 'a{character}b'\n", codepage)
    assert rules_of(scan_mojibake(line, "snippet.py")) == {"MOJ-1"}


@pytest.mark.parametrize("codepage", CODEPAGES)
def test_text_damaged_twice_is_still_flagged(codepage: str) -> None:
    twice = damaged(damaged(ORIGINAL, codepage), codepage)
    assert rules_of(scan_mojibake(twice, "snippet.py")) == {"MOJ-1"}


@pytest.mark.parametrize("text", [case[1] for case in CLEAN], ids=[case[0] for case in CLEAN])
def test_clean_text_is_not_flagged(text: str) -> None:
    assert scan_mojibake(text, "snippet.py") == []


def test_a_finding_carries_the_line_and_the_label() -> None:
    text = "x = 1\n\n" + DAMAGED_LINE + "y = 2\n" + damaged("# a — b\n", "cp1252")
    findings = scan_mojibake(text, "tests/mod.py")
    assert [(f.path, f.line, f.rule) for f in findings] == [
        ("tests/mod.py", 3, "MOJ-1"),
        ("tests/mod.py", 5, "MOJ-1"),
    ]
