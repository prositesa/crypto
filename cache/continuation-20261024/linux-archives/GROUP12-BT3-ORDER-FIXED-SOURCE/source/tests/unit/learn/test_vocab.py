"""LE0 closed data vocab including the later three-layer amendment."""

from typing import Any

import pytest

from trader_domain.learn_vocab import (
    REASON_WORDING,
    ChangeKind,
    Direction,
    FreezeMode,
    LearnLayer,
    ReasonCode,
    reason_wording,
)


def test_original_nine_layer_prefix_is_preserved_and_documented_amendments_append() -> None:
    assert tuple(layer.value for layer in LearnLayer) == (
        "BRAIN_WEIGHT",
        "BRAIN_CALIBRATION",
        "ROUTING",
        "RULE_PARAM",
        "RULE_STATE",
        "REGIME_PREFERENCE",
        "SYMBOL_THROTTLE",
        "COST_MODEL",
        "STRATEGY_VERSION",
        "WORKING_LIMITS",
        "CHARTER_ADDITIONS",
        "STRATEGY_AUTHORING",
    )


def test_direction_freeze_and_change_kind_are_the_exact_closed_catalogues() -> None:
    assert tuple(item.value for item in Direction) == ("TIGHTEN", "LOOSEN", "NEUTRAL", "MIXED")
    assert tuple(item.value for item in FreezeMode) == ("OFF", "HOLD", "FULL", "REVERT_TO_BASELINE")
    assert tuple(item.value for item in ChangeKind) == (
        "PROPOSE",
        "STAGE_ENTER",
        "STAGE_PASS",
        "STAGE_FAIL",
        "EFFECT",
        "THROTTLE",
        "OFF",
        "RECOVER",
        "ROLLBACK",
        "DEMOTE",
        "RETIRE",
        "UNDO",
        "RESTORE",
        "FREEZE",
        "UNFREEZE",
        "SAFE_HOLD",
        "SAFE_CLEAR",
        "PIN",
        "UNPIN",
        "EXPIRE",
    )


def test_reason_wording_is_complete_fixed_bilingual_and_read_only() -> None:
    assert tuple(REASON_WORDING) == tuple(ReasonCode)
    assert len(ReasonCode) == 31
    for code in ReasonCode:
        wording = reason_wording(code)
        assert wording.en
        assert wording.ar
        assert any("\u0600" <= char <= "\u06ff" for char in wording.ar)
    mapping: Any = REASON_WORDING
    with pytest.raises(TypeError):
        mapping[ReasonCode.SAFE_HOLD] = reason_wording(ReasonCode.USER_FREEZE)


def test_string_reason_cannot_be_coerced_to_a_native_catalogue_member() -> None:
    value: Any = "SAFE_HOLD"
    with pytest.raises(TypeError, match="native"):
        reason_wording(value)
