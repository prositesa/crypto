"""HYG rules flag import-time work, mutable global state and silenced code rules."""

import pytest

from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.sources import rules_of, scan_text

VIOLATING: list[tuple[str, str, str]] = [
    ("call statement", "print('x')\n", "HYG-1"),
    ("registration call", "import atexit\natexit.register(f)\n", "HYG-1"),
    ("for loop", "for i in range(3):\n    pass\n", "HYG-1"),
    ("with block", "with open('f', 'rb') as h:\n    pass\n", "HYG-1"),
    ("augmented assignment", "x = 0\nx += 1\n", "HYG-1"),
    ("raise", "raise RuntimeError('x')\n", "HYG-1"),
    (
        "call inside a platform guard",
        "import sys\nif sys.platform == 'win32':\n    setup()\n",
        "HYG-1",
    ),
    ("call inside try", "try:\n    setup()\nexcept OSError:\n    pass\n", "HYG-1"),
    ("empty dict", "_CACHE = {}\n", "HYG-2"),
    ("empty list", "_items = []\n", "HYG-2"),
    ("dict()", "REGISTRY = dict()\n", "HYG-2"),
    ("set()", "SEEN = set()\n", "HYG-2"),
    ("defaultdict", "from collections import defaultdict\nD = defaultdict(list)\n", "HYG-2"),
    ("annotated empty", "from typing import Final\nC: Final[dict[str, int]] = {}\n", "HYG-2"),
    ("table that is mutated", "TABLE = {'a': 1}\n\n\ndef put(k):\n    TABLE[k] = 1\n", "HYG-2"),
    ("list that is appended to", "L = [1]\n\n\ndef f():\n    L.append(2)\n", "HYG-2"),
    ("dict.update", "T = {'a': 1}\n\n\ndef f():\n    T.update(b=2)\n", "HYG-2"),
    ("deleted item", "T = {'a': 1}\n\n\ndef f():\n    del T['a']\n", "HYG-2"),
    ("global statement", "def f():\n    global x\n    x = 1\n", "HYG-3"),
]

CLEAN: list[tuple[str, str]] = [
    (
        "definitions",
        '"""Doc."""\nimport os\nX = 1\n\n\ndef f():\n    return os.sep\n\n\nclass C: ...\n',
    ),
    ("attribute docstring", 'X = 1\n"""What X is."""\n'),
    ("ellipsis", "...\n"),
    ("__all__ list", "__all__ = ['a', 'b']\n"),
    ("constant table never mutated", "TABLE = {'a': 1}\n\n\ndef get(k):\n    return TABLE[k]\n"),
    (
        "same name as a local",
        "T = {'a': 1}\n\n\ndef f():\n    T = {}\n    T['b'] = 2\n    return T\n",
    ),
    (
        "parameter shadows",
        "T = [1]\n\n\ndef f(T):\n    T.append(1)\n",
    ),
    ("typing guard", "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import os\n"),
    ("import fallback", "try:\n    import tomllib\nexcept ImportError:\n    tomllib = None\n"),
    ("platform import", "import sys\nif sys.platform == 'win32':\n    import msvcrt\n"),
    ("main guard", "def main(): ...\n\n\nif __name__ == '__main__':\n    main()\n"),
    ("type variable", "from typing import TypeVar\nT = TypeVar('T')\n"),
    ("logger", "import logging\nlogger = logging.getLogger(__name__)\n"),
    ("tuple and frozenset", "A = (1, 2)\nB = frozenset({1})\n"),
    ("local mutable", "def f():\n    items = []\n    items.append(1)\n    return items\n"),
    ("instance state", "class C:\n    def __init__(self):\n        self.items = []\n"),
]


@pytest.mark.parametrize(
    ("source", "rule"), [case[1:] for case in VIOLATING], ids=[case[0] for case in VIOLATING]
)
def test_violating_snippet_is_flagged(source: str, rule: str) -> None:
    assert rules_of(scan_text(scan_import_time_state, source)) == {rule}


@pytest.mark.parametrize("source", [case[1] for case in CLEAN], ids=[case[0] for case in CLEAN])
def test_clean_snippet_is_not_flagged(source: str) -> None:
    assert scan_text(scan_import_time_state, source) == []


SUPPRESSIONS: list[tuple[str, str, bool]] = [
    ("blanket", "x = 1  # noqa\n", True),
    ("magic number", "x = 1  # noqa: PLR2004\n", True),
    ("magic number with a reason", "x = 1  # noqa: PLR2004 - two characters\n", True),
    ("clock", "x = 1  # noqa: TID251\n", True),
    ("encoding in a list", "x = 1  # noqa: E501, PLW1514\n", True),
    ("naive datetime", "x = 1  # noqa: DTZ005\n", True),
    ("lower case code", "x = 1  # NOQA: plr2004\n", True),
    ("other rule", "x = 1  # noqa: E501\n", False),
    ("assert rule", "x = 1  # noqa: S101\n", False),
    ("inside a string", "x = '# noqa: PLR2004'\n", False),
    ("no comment", "x = 1\n", False),
]


@pytest.mark.parametrize(
    ("source", "flagged"),
    [case[1:] for case in SUPPRESSIONS],
    ids=[case[0] for case in SUPPRESSIONS],
)
def test_suppression_of_a_code_rule_is_flagged(source: str, flagged: bool) -> None:
    findings = scan_suppressions(source, "snippet.py")
    assert bool(findings) is flagged
    assert rules_of(findings) <= {"HYG-4"}
