"""The portal text catalogue follows its native emitters and stays immutable."""

from dataclasses import FrozenInstanceError
from typing import cast

import pytest

from trader_domain.market_quality import NoTradeCode
from trader_domain.portal_codes import (
    _CASH_TEXT,
    _LEARN_TEXT,
    _MISS_TEXT,
    _RISK_ARABIC,
    CODE_TEXT,
    CodeText,
    ReasonCode,
    _catalogue,
)
from trader_domain.risk_cash import CashMarginRefusal
from trader_domain.risk_codes import RiskCode
from trader_domain.scan_vocab import MissReason


def test_current_emitters_have_exactly_one_bilingual_row() -> None:
    expected = (
        {code.value for code in RiskCode}
        | {code.value for code in NoTradeCode}
        | {code.value for code in CashMarginRefusal}
        | {reason.value for reason in MissReason}
        | {reason.value for reason in ReasonCode}
    )
    assert set(CODE_TEXT) == expected
    assert len(CODE_TEXT) == len(expected)
    assert len(ReasonCode) == 31
    assert all(type(row) is CodeText for row in CODE_TEXT.values())
    assert all(CODE_TEXT[code.value].en == code.message for code in RiskCode)


def test_missing_native_code_is_refused_before_publication() -> None:
    risk = dict(_RISK_ARABIC)
    del risk[RiskCode.NO_STOP]
    with pytest.raises(ValueError, match="coverage differs"):
        _catalogue(risk, dict(_CASH_TEXT), dict(_MISS_TEXT), dict(_LEARN_TEXT))
    cash = dict(_CASH_TEXT)
    del cash[CashMarginRefusal.CASH_INSUFFICIENT]
    with pytest.raises(ValueError, match="coverage differs"):
        _catalogue(dict(_RISK_ARABIC), cash, dict(_MISS_TEXT), dict(_LEARN_TEXT))
    miss = dict(_MISS_TEXT)
    del miss[MissReason.NO_ROUTE]
    with pytest.raises(ValueError, match="coverage differs"):
        _catalogue(dict(_RISK_ARABIC), dict(_CASH_TEXT), miss, dict(_LEARN_TEXT))
    learn = dict(_LEARN_TEXT)
    del learn[ReasonCode.DECAY_OFF]
    with pytest.raises(ValueError, match="coverage differs"):
        _catalogue(dict(_RISK_ARABIC), dict(_CASH_TEXT), dict(_MISS_TEXT), learn)
    cash = dict(_CASH_TEXT)
    cash[CashMarginRefusal.LIMIT_RISK_PER_TRADE] = CodeText(ar="نص متعارض", en="Conflicting text")
    with pytest.raises(ValueError, match="duplicate code text differs"):
        _catalogue(dict(_RISK_ARABIC), cash, dict(_MISS_TEXT), dict(_LEARN_TEXT))


def test_fixed_golden_text_does_not_depend_on_code_member_names() -> None:
    assert CODE_TEXT["RISK.NO_STOP"] == CodeText(
        ar="وقف الخسارة إلزامي.", en="A stop is mandatory."
    )
    assert CODE_TEXT["RISK.CASH_INSUFFICIENT"] == CodeText(
        ar="الرصيد النقدي المتاح في المجمع المخصص غير كافٍ.",
        en="The designated cash pool is insufficient.",
    )
    assert CODE_TEXT["NO_ROUTE"] == CodeText(
        ar="لا يوجد مسار منصة مؤهل.", en="No eligible venue route exists."
    )
    assert CODE_TEXT["DECAY_OFF"] == CodeText(
        ar="توقّف التعلّم بعد استمرار تدهور الأداء.",
        en="Learning is disabled after sustained performance decay.",
    )


def test_catalogue_and_rows_are_immutable() -> None:
    mutable = cast("dict[str, CodeText]", CODE_TEXT)
    with pytest.raises(TypeError):
        mutable["RISK.NO_STOP"] = CODE_TEXT["RISK.NO_STOP"]
    with pytest.raises(FrozenInstanceError):
        CODE_TEXT["RISK.NO_STOP"].ar = "نص آخر"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("arabic", "english", "error"),
    [
        (None, "Valid text", TypeError),
        ("نص صالح", None, TypeError),
        ("", "Valid text", ValueError),
        (" نص صالح", "Valid text", ValueError),
        ("نص صالح", " Valid text", ValueError),
        ("نص\nآخر", "Valid text", ValueError),
        ("نص {متغير}", "Valid text", ValueError),
        ("نص صالح", "Invalid {value}", ValueError),
        ("نص\u202a آخر", "Valid text", ValueError),
        ("English only", "Valid text", ValueError),
        ("نص صالح", "نص غير إنجليزي", ValueError),
        ("نص صالح", "12345", ValueError),
    ],
)
def test_text_is_fixed_single_line_and_in_the_declared_language(
    arabic: object, english: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        CodeText(ar=arabic, en=english)  # type: ignore[arg-type]
