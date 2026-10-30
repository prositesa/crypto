"""Rule family MOJ: no code file holds UTF-8 text that was read as a Windows code page and saved.

The laptop's ANSI code page is cp1256 (``encoding.py``). A tool that reads a UTF-8 file with it
and writes the text back turns the section sign of ``M§84`` into U+0622 U+00A7: commit 720537345
did that to five spec citations of ``src/trader/config/keys.py``. The damaged file still parses,
passes ruff and every behaviour test, and a search for ``M§`` no longer finds the citation.

This rule looks for the exact damaged form of each character the project writes outside ASCII in
prose, as cp1256 and cp1252 (the Western default) render its UTF-8 bytes. A file damaged twice
still holds the once-damaged form, so it is found as well.

Rules:
    MOJ-1  a line holds the damaged form of a guarded character
"""

import unicodedata
from types import MappingProxyType
from typing import Final

from tests.architecture.rules.sources import Violation

# The section sign of the spec citations, the em and en dashes, the four curly quotes, the
# ellipsis, the middle dot, the right arrow, e-acute, and the two commonest letters of the
# user's Arabic.
GUARDED: Final = "\u00a7\u2014\u2013\u2018\u2019\u201c\u201d\u2026\u00b7\u2192\u00e9\u0627\u0644"
CODEPAGES: Final = ("cp1256", "cp1252")


def _damaged_forms() -> dict[str, str]:
    """Each damaged form, mapped to the character and the code page that produce it."""
    forms: dict[str, str] = {}
    for character in GUARDED:
        for codepage in CODEPAGES:
            try:
                damaged = character.encode("utf-8").decode(codepage)
            except UnicodeDecodeError:
                continue
            name = unicodedata.name(character)
            forms.setdefault(damaged, f"U+{ord(character):04X} {name} read as {codepage}")
    return forms


DAMAGED: Final = MappingProxyType(_damaged_forms())


def scan_mojibake(text: str, label: str) -> list[Violation]:
    """Flag every line of ``text`` that holds the damaged form of a guarded character."""
    return sorted(
        Violation(label, number, "MOJ-1", f"{form!a} is {what}")
        for number, line in enumerate(text.splitlines(), 1)
        for form, what in DAMAGED.items()
        if form in line
    )
