"""Reviewer probe (not committed): no source file carries UTF-8 text decoded as cp1256 and re-saved."""

from tests.conftest import PROJECT_ROOT

# "§" (C2 A7) read as cp1256 becomes "آ§"; "—" (E2 80 94) becomes "â€”" in cp1252.
_MARKERS = ("آ§", "â€")


def test_no_source_file_carries_section_sign_or_dash_mojibake() -> None:
    hits = [
        f"{path.relative_to(PROJECT_ROOT).as_posix()}:{number}"
        for path in sorted((PROJECT_ROOT / "src").rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if any(marker in line for marker in _MARKERS)
    ]
    assert hits == []
