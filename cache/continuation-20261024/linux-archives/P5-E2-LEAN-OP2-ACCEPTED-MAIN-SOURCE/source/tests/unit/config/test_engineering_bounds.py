"""The accepted engineering bounds (review finding F13): numeric limits that no document id fixes.

The code rule allows a numeric constant only with a cited document id or as a configuration key.
Thirteen bounds are neither; ``docs/evidence/step-1b/config-deferred-keys-and-bounds.md`` section 3
lists them as an accepted deviation. These tests keep that table true: each row names a real
constant, the stated bound equals the constant's value today, the defining module carries the id,
and ids are unique and contiguous. A constant changed without the table fails here.
"""

import importlib
import re
from pathlib import Path
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT

EVIDENCE: Final = (
    PROJECT_ROOT / "docs" / "evidence" / "step-1b" / "config-deferred-keys-and-bounds.md"
)
ROW: Final = re.compile(r"^\| (EB-\d\d) \| `([\w.]+)` \| `([^`]+)` \| (.+) \|$")


def table_rows() -> list[tuple[str, str, str, str]]:
    text = EVIDENCE.read_text(encoding="utf-8")
    begin = text.index("## 3. Accepted engineering bounds")
    block = text[begin : text.index("\n## 4.", begin)]
    rows = []
    for line in block.splitlines():
        match = ROW.match(line)
        if match:
            rows.append((match[1], match[2], match[3], match[4]))
    return rows


def resolve(location: str) -> tuple[object, str, Path]:
    """The value of ``module.attribute`` and the path of its module's source."""
    module_name, _, attribute = location.rpartition(".")
    module = importlib.import_module(module_name)
    assert module.__file__ is not None
    return getattr(module, attribute), attribute, Path(module.__file__)


ROWS = table_rows()
IDS = [row[0] for row in ROWS]


def test_the_table_has_the_thirteen_rows_with_contiguous_ids() -> None:
    assert [row[0] for row in ROWS] == [f"EB-{number:02d}" for number in range(1, 14)]


def test_the_findings_named_bounds_are_listed() -> None:
    """F13 names these six explicitly."""
    locations = {row[1] for row in ROWS}
    assert {
        "trader.config.registry.MAX_VALUE_JSON_CHARS",
        "trader.config.bootstrap.MAX_BOOTSTRAP_BYTES",
        "trader.config.keys.MAX_TEXT_CHARS",
        "trader.store.constants.HOLDER_RECORD_MAX_BYTES",
        "trader.config.bootstrap.RELEASE_RE",
        "trader.config.keys._SYMBOL",
    } <= locations


@pytest.mark.parametrize(("ident", "location", "bound", "_why"), ROWS, ids=IDS)
def test_each_row_names_a_real_constant_whose_value_is_the_stated_bound(
    ident: str, location: str, bound: str, _why: str
) -> None:
    value, _attribute, _path = resolve(location)
    if isinstance(value, int) and not isinstance(value, bool):
        assert str(value) == bound, ident
    else:
        assert isinstance(value, str), ident
        assert bound in value, ident  # a pattern quantifier such as {0,63}


@pytest.mark.parametrize(("ident", "location", "_bound", "_why"), ROWS, ids=IDS)
def test_the_defining_module_carries_the_id(
    ident: str, location: str, _bound: str, _why: str
) -> None:
    _value, attribute, path = resolve(location)
    source = path.read_text(encoding="utf-8")
    assert re.search(rf"\b{ident}\b", source), f"{path.name} does not mention {ident}"
    assert attribute in source


def test_a_changed_constant_would_be_caught() -> None:
    """The comparison above can fail: a stale bound text does not match the live value."""
    value, _attribute, _path = resolve("trader.config.registry.MAX_VALUE_JSON_CHARS")
    assert str(value) == "65536"
    assert str(value) != "65537"
    pattern, _name, _where = resolve("trader.config.bootstrap.RELEASE_RE")
    assert isinstance(pattern, str)
    assert "{0,63}" in pattern
    assert "{0,64}" not in pattern
