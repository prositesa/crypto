"""Finite local mode contracts preserve binary I/O and real encoding refusals."""

import pytest

from tests.architecture.rules.encoding import scan_encodings
from tests.architecture.rules.sources import scan_text


@pytest.mark.parametrize(
    "source",
    [
        (
            "from typing import Literal\n"
            "import os\n"
            'def stream(fd: int, mode: Literal["rb", "wb"]):\n'
            "    return os.fdopen(fd, mode, buffering=0)\n"
        ),
        (
            "import typing as t\n"
            "import os\n"
            'def stream(fd, /, *, mode: t.Literal["rb"]):\n'
            "    return os.fdopen(fd, mode=mode)\n"
        ),
        (
            "from typing import Literal as Mode\n"
            "import os\n"
            "class Files:\n"
            '    def stream(self, fd, mode: Mode["rb", "wb"]):\n'
            "        return os.fdopen(fd, mode)\n"
        ),
        (
            "from typing import Literal\n"
            "import gzip\n"
            'def stream(path, mode: Literal["r", "wb"]):\n'
            "    return gzip.open(path, mode)\n"
        ),
        (
            "from typing import Literal\n"
            "import os\n"
            "def stream(fd, mode: \"Literal['rb', 'wb']\"):\n"
            "    def other(mode):\n"
            "        mode = 'r'\n"
            "    return os.fdopen(fd, mode)\n"
        ),
    ],
)
def test_closed_binary_literal_parameter_modes_are_accepted(source: str) -> None:
    assert scan_text(scan_encodings, source) == []


@pytest.mark.parametrize(
    ("body", "rule"),
    [
        (
            ('def stream(fd, mode: Literal["r"]):\n    return os.fdopen(fd, mode)'),
            "ENC-1",
        ),
        (
            ('def stream(fd, mode: Literal["rb", "r"]):\n    return os.fdopen(fd, mode)'),
            "ENC-2",
        ),
        (
            ("def stream(fd, mode: str):\n    return os.fdopen(fd, mode)"),
            "ENC-2",
        ),
        (
            (
                'def stream(fd, mode: Literal["rb"]):\n'
                '    mode = "r"\n'
                "    return os.fdopen(fd, mode)"
            ),
            "ENC-2",
        ),
        (
            ('def stream(fd, mode: Literal["rb"]):\n    return os.fdopen(fd, mode, **options)'),
            "ENC-2",
        ),
        (
            (
                'def stream(fd, mode: Literal["rb"]):\n'
                "    exec(code)\n"
                "    return os.fdopen(fd, mode)"
            ),
            "ENC-2",
        ),
        (
            ('def stream(fd, mode: Literal["rb"] = os.fdopen(0, mode)):\n    return None'),
            "ENC-2",
        ),
        (
            (
                'def stream(fd, mode: Literal["rb"]):\n'
                "    def nested():\n"
                "        return os.fdopen(fd, mode)\n"
                "    return nested()"
            ),
            "ENC-2",
        ),
        (
            ('def stream(fd, mode: Literal["rb"]):\n    del mode\n    return os.fdopen(fd, mode)'),
            "ENC-2",
        ),
        (
            ('def stream(fd, mode: Literal["rb"]):\n    mode: str\n    return os.fdopen(fd, mode)'),
            "ENC-2",
        ),
    ],
)
def test_text_unknown_and_rebound_modes_keep_encoding_refusal(body: str, rule: str) -> None:
    source = "from typing import Literal\nimport os\n" + body + "\n"
    assert [row.rule for row in scan_text(scan_encodings, source)] == [rule]


@pytest.mark.parametrize("errors", ['"replace"', '"ignore"', "policy"])
def test_strict_ascii_guard_remains_unchanged(errors: str) -> None:
    source = f'open("log", "r", encoding="ascii", errors={errors})'
    assert [row.rule for row in scan_text(scan_encodings, source)] == ["ENC-3"]


@pytest.mark.parametrize(
    "body",
    [
        (
            "    def change():\n"
            "        nonlocal mode\n"
            '        mode = "r"\n'
            "    change()\n"
            "    return os.fdopen(fd, mode)"
        ),
        (
            '    def other(value=(mode := "r")):\n'
            "        return value\n"
            "    return os.fdopen(fd, mode)"
        ),
        ("    return [os.fdopen(fd, mode) for mode in modes]"),
        (
            "    match value:\n"
            '        case {"mode": mode}:\n'
            "            pass\n"
            "    return os.fdopen(fd, mode)"
        ),
    ],
)
def test_other_lexical_binding_paths_cannot_borrow_the_outer_literal(body: str) -> None:
    source = 'from typing import Literal\nimport os\ndef stream(fd, mode: Literal["rb"]):\n' + body
    compile(source, "mode-lexical-binding.py", "exec")
    assert [row.rule for row in scan_text(scan_encodings, source)] == ["ENC-2"]


@pytest.mark.parametrize(
    "header", ['(mode := "r") and object', 'object, metaclass=(mode := "r") and type']
)
def test_class_header_rebinding_cannot_borrow_binary_parameter(header: str) -> None:
    source = (
        "from typing import Literal\nimport os\n"
        'def stream(fd, mode: Literal["rb"]):\n'
        f"    class Local({header}):\n        pass\n"
        "    return os.fdopen(fd, mode)\n"
    )
    compile(source, "class-header-mode.py", "exec")
    assert [row.rule for row in scan_text(scan_encodings, source)] == ["ENC-2"]


def test_outermost_comprehension_iterable_keeps_enclosing_binary_parameter() -> None:
    source = (
        "from typing import Literal\nimport os\n"
        'def stream(fd, mode: Literal["rb"]):\n'
        "    return [mode for mode in os.fdopen(fd, mode)]\n"
    )
    compile(source, "outer-iterable-mode.py", "exec")
    assert scan_text(scan_encodings, source) == []
