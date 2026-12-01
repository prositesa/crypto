"""Independent AST-only control for the isolated symbolic enum scope repair.

The temporary carrier contains only public helper snapshots under tools/. These tests
import no product code, invoke no subprocess and change no source or file.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

BEFORE_SHA256 = "5aff8559cd87590efde3e560037cbec1d1a07af75e038e86ea2b70b329d54585"
CANDIDATE_SHA256 = "cb734ec1169c731463cdf291c58d0fce4ca9cee0738e442a89beaabbe290f41b"
MODULES = {
    "trader_domain.risk_control": (
        "from enum import Enum, StrEnum\nfrom decimal import Decimal\n"
        "MAX_LEVERAGE=3\nMAX_FEE_BPS=Decimal('5')\n"
        "class RiskBook(StrEnum):\n    PAPER='PAPER'\n    LIVE='LIVE'\n"
        "class ManageAction(StrEnum):\n    TIGHTEN_STOP='TIGHTEN_STOP'\n    CLOSE='CLOSE'\n"
        "class Numeric(Enum):\n    MAX_LEVERAGE=3\n"
        "class NumericText(StrEnum):\n    MAX_LEVERAGE='3'\n    MAX_FEE='1e3'\n    MAX_LOSS='NaN'\n    MAX_MARGIN='Infinity'\n"
        "class DecimalValue(Enum):\n    MAX_LEVERAGE=Decimal('3')\n"
        "class Custom(StrEnum):\n    TIGHTEN_STOP='TIGHTEN_STOP'\n    def __eq__(self, other):\n        return True\n"
    )
}
PREFIX = "from trader_domain.risk_control import RiskBook, ManageAction, Numeric, NumericText, DecimalValue, Custom, MAX_LEVERAGE, MAX_FEE_BPS\n"
# Independently stated scope, not inferred from either helper or its selfcheck.
CASES = (
    ("book_row", "rows=[RiskBook.PAPER]\n", True, False),
    ("book_equal", "assert actual == RiskBook.PAPER\n", True, False),
    ("stop_membership", "assert actual in (ManageAction.TIGHTEN_STOP, ManageAction.CLOSE)\n", True, False),
    ("stop_serialized", "rows=[ManageAction.TIGHTEN_STOP.value, ManageAction.TIGHTEN_STOP.name]\n", True, False),
    ("book_param_value", "@pytest.mark.parametrize('book', [RiskBook.PAPER])\ndef test_a(book):\n    assert actual == book.value\n", True, False),
    ("numeric_row", "rows=[Numeric.MAX_LEVERAGE]\n", True, True),
    ("numeric_identity", "assert actual is Numeric.MAX_LEVERAGE\n", False, True),
    ("numeric_value", "rows=[Numeric.MAX_LEVERAGE.value]\n", True, True),
    ("numeric_string", "rows=[NumericText.MAX_LEVERAGE]\n", True, True),
    ("exponent_string", "rows=[NumericText.MAX_FEE.value]\n", True, True),
    ("nan_string", "rows=[NumericText.MAX_LOSS.value]\n", True, True),
    ("infinity_string", "rows=[NumericText.MAX_MARGIN.value]\n", True, True),
    ("decimal_enum", "rows=[DecimalValue.MAX_LEVERAGE]\n", True, True),
    ("decimal_scalar", "rows=[MAX_FEE_BPS]\n", True, True),
    ("custom_enum", "rows=[Custom.TIGHTEN_STOP]\n", True, True),
    ("risk_limit", "rows=[MAX_LEVERAGE]\n", True, True),
    ("risk_limit_independently_pinned", "assert MAX_LEVERAGE == 3\nrows=[MAX_LEVERAGE]\n", False, False),
)


def _load(source: str, name: str) -> dict:
    code = compile(source, name, "exec")
    namespace = {"__name__": "isolated_oracle_control", "__file__": name}
    exec(code, namespace)
    return namespace


@pytest.fixture(scope="module")
def helpers() -> tuple[dict, dict, str]:
    project_root = Path(__file__).resolve().parents[3]
    before_path = project_root / "tools/p11_oracle_baseline.py"
    candidate_path = project_root / "tools/p11_oracle_candidate.py"
    before_raw, candidate_raw = before_path.read_bytes(), candidate_path.read_bytes()
    assert hashlib.sha256(before_raw).hexdigest() == BEFORE_SHA256
    assert hashlib.sha256(candidate_raw).hexdigest() == CANDIDATE_SHA256
    before = _load(before_raw.decode("utf-8"), str(before_path))
    candidate_source = candidate_raw.decode("utf-8")
    candidate = _load(candidate_source, str(candidate_path))
    return before, candidate, candidate_source


def _outcome(namespace: dict, name: str, source: str) -> bool:
    return bool(namespace["findings"](PREFIX + source, name, read_module=MODULES.get))


def test_all_original_and_candidate_internal_controls(helpers: tuple[dict, dict, str]) -> None:
    before, candidate, _ = helpers
    original_count = before["selfcheck"]()
    candidate_count = candidate["selfcheck"]()
    assert original_count > 0
    assert candidate_count == original_count + 16


@pytest.mark.parametrize("name,source,expected_before,expected_candidate", CASES)
def test_symbolic_codes_and_financial_values_have_independent_expected_scope(
    helpers: tuple[dict, dict, str],
    name: str,
    source: str,
    expected_before: bool,
    expected_candidate: bool,
) -> None:
    before, candidate, _ = helpers
    assert _outcome(before, name, source) is expected_before
    assert _outcome(candidate, name, source) is expected_candidate


def test_removing_the_semantic_exemption_breaks_the_symbolic_code_control(
    helpers: tuple[dict, dict, str],
) -> None:
    _, candidate, source = helpers
    control = "rows=[RiskBook.PAPER]\n"
    assert not _outcome(candidate, "book_row", control)
    changed = source.replace("if symbolic_enum(node.value):", "if False:").replace(
        "if symbolic_enum(node):", "if False:"
    )
    assert changed != source
    mutant = _load(changed, "symbolic_exemption_removed")
    assert _outcome(mutant, "book_row", control)


@pytest.mark.parametrize("control", ["rows=[Numeric.MAX_LEVERAGE]\n", "rows=[NumericText.MAX_LEVERAGE]\n"])
def test_an_overbroad_enum_exemption_breaks_the_financial_control(
    helpers: tuple[dict, dict, str], control: str
) -> None:
    _, candidate, source = helpers
    assert _outcome(candidate, "numeric", control)
    changed = source.replace("if symbolic_enum(node.value):", "if enum_ref(node.value):").replace(
        "if symbolic_enum(node):", "if enum_ref(node):"
    )
    assert changed != source
    mutant = _load(changed, "overbroad_enum_exemption")
    assert not _outcome(mutant, "numeric", control)
