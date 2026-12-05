"""No dead key ships: every Phase 3 key is read by a module outside the configuration package.

Phase 3 registered 57 keys in three groups (``PHASE_3_KEYS``: the 36 ``data.*`` thresholds,
``PHASE_3_HUB_KEYS``: ``data.exchange_info.refresh_s``, the 9 ``stream.*`` and 8 ``book.*`` keys,
``PHASE_3_HISTORY_KEYS``: the 3 ``intel.history.*`` keys). A key that nothing reads is configuration
that looks like a setting and changes nothing, so the plan (task T19) asks for a test.

"Read" is a grep-based reading of the source: the name of the key is a string constant (not a
docstring, not a comment) of at least one module of ``src/`` that is not part of ``trader.config``.
``trader.marketdata`` and ``trader_domain`` may not import the configuration, so they carry the key
NAMES in tuples (``SETTINGS_KEYS``, ``POLICY_KEYS``, ``HISTORY_SETTINGS_KEYS``) and the composition
root hands them the values; the test finds exactly those tuples. The scanner itself is proven to
fail on a docstring-only mention and on a module of the configuration package.
"""

import ast
from collections.abc import Iterable
from pathlib import Path
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader.config import keys as k

SRC: Final = PROJECT_ROOT / "src"
CONFIG_PACKAGE: Final = ("trader", "config")
ALL_PHASE_3_KEYS: Final = (*k.PHASE_3_KEYS, *k.PHASE_3_HUB_KEYS, *k.PHASE_3_HISTORY_KEYS)
NAMES: Final = [key.name for key in ALL_PHASE_3_KEYS]


def string_constants(source: str) -> set[str]:
    """Every string constant of ``source`` that is code: docstrings are prose and are left out."""
    tree = ast.parse(source)
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    }


def outside_the_configuration(paths: Iterable[Path], base: Path) -> list[Path]:
    """The files that are not inside ``trader/config`` of ``base``."""
    return [
        path
        for path in paths
        if path.relative_to(base).parts[: len(CONFIG_PACKAGE)] != CONFIG_PACKAGE
    ]


def readers_of(names: Iterable[str], base: Path = SRC) -> dict[str, list[str]]:
    """Name -> the modules (posix paths under ``base``) outside the configuration that carry it."""
    constants = {
        path: string_constants(path.read_text(encoding="utf-8"))
        for path in outside_the_configuration(sorted(base.rglob("*.py")), base)
    }
    return {
        name: [
            path.relative_to(base).as_posix() for path, found in constants.items() if name in found
        ]
        for name in names
    }


READERS: Final = readers_of(NAMES)


def test_there_are_fifty_seven_phase_3_keys_in_three_groups() -> None:
    assert (len(k.PHASE_3_KEYS), len(k.PHASE_3_HUB_KEYS), len(k.PHASE_3_HISTORY_KEYS)) == (
        36,
        18,
        3,
    )
    assert len(set(NAMES)) == len(NAMES) == 57


@pytest.mark.parametrize("name", NAMES)
def test_every_phase_3_key_is_read_by_a_module_outside_the_configuration(name: str) -> None:
    assert READERS[name], f"{name} is registered and nothing reads it: a dead key"


def test_every_data_key_is_read_by_the_quality_model_and_every_other_key_by_its_settings() -> None:
    for key in k.PHASE_3_KEYS:
        assert "trader_domain/market_quality.py" in READERS[key.name], key.name
    for key in k.PHASE_3_HUB_KEYS:
        assert "trader/marketdata/settings.py" in READERS[key.name], key.name
    for key in k.PHASE_3_HISTORY_KEYS:
        assert "trader/marketdata/history.py" in READERS[key.name], key.name


# --- the scanner can fail ------------------------------------------------------------------------


def test_a_name_that_only_a_docstring_mentions_is_not_read() -> None:
    source = '"""data.imaginary_key is described here."""\n\nVALUE = 1\n'
    assert "data.imaginary_key" not in string_constants(source)


def test_a_name_in_a_comment_is_not_read() -> None:
    assert "data.imaginary_key" not in string_constants("VALUE = 1  # data.imaginary_key\n")


def test_a_name_in_a_string_constant_is_read() -> None:
    assert "data.imaginary_key" in string_constants('NAMES = ("data.imaginary_key",)\n')


def test_a_name_in_a_function_docstring_is_not_read_but_the_same_name_in_code_is() -> None:
    source = 'def f() -> str:\n    """data.imaginary_key"""\n    return "data.imaginary_key"\n'
    assert "data.imaginary_key" in string_constants(source)
    prose_only = 'def f() -> None:\n    """data.imaginary_key"""\n'
    assert "data.imaginary_key" not in string_constants(prose_only)


def test_the_configuration_package_does_not_count_as_a_reader(tmp_path: Path) -> None:
    config = tmp_path / "trader" / "config"
    market = tmp_path / "trader" / "marketdata"
    config.mkdir(parents=True)
    market.mkdir(parents=True)
    (config / "keys.py").write_text('NAME = "data.imaginary_key"\n', encoding="utf-8")
    (market / "settings.py").write_text('NAMES = ("data.other_key",)\n', encoding="utf-8")
    found = readers_of(["data.imaginary_key", "data.other_key"], tmp_path)
    assert found == {"data.imaginary_key": [], "data.other_key": ["trader/marketdata/settings.py"]}
