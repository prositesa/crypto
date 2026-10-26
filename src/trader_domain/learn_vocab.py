"""LE0/LE1 data vocabulary, amended learning layers L1-L12 (pure L0).

Plan learning-design/PLAN.md LE0, table3.1 and the later L10/L11/L12 amendments.
These names and display labels grant no config write or trading authority. Actual LE0
ClassS/AdaptActivator admission remains a separate Core dependency owned by ROOT.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class LearnLayer(StrEnum):
    BRAIN_WEIGHT = "BRAIN_WEIGHT"
    BRAIN_CALIBRATION = "BRAIN_CALIBRATION"
    ROUTING = "ROUTING"
    RULE_PARAM = "RULE_PARAM"
    RULE_STATE = "RULE_STATE"
    REGIME_PREFERENCE = "REGIME_PREFERENCE"
    SYMBOL_THROTTLE = "SYMBOL_THROTTLE"
    COST_MODEL = "COST_MODEL"
    STRATEGY_VERSION = "STRATEGY_VERSION"
    WORKING_LIMITS = "WORKING_LIMITS"
    CHARTER_ADDITIONS = "CHARTER_ADDITIONS"
    STRATEGY_AUTHORING = "STRATEGY_AUTHORING"


class Direction(StrEnum):
    TIGHTEN = "TIGHTEN"
    LOOSEN = "LOOSEN"
    NEUTRAL = "NEUTRAL"
    MIXED = "MIXED"


class FreezeMode(StrEnum):
    OFF = "OFF"
    HOLD = "HOLD"
    FULL = "FULL"
    REVERT_TO_BASELINE = "REVERT_TO_BASELINE"


class ChangeKind(StrEnum):
    PROPOSE = "PROPOSE"
    STAGE_ENTER = "STAGE_ENTER"
    STAGE_PASS = "STAGE_PASS"
    STAGE_FAIL = "STAGE_FAIL"
    EFFECT = "EFFECT"
    THROTTLE = "THROTTLE"
    OFF = "OFF"
    RECOVER = "RECOVER"
    ROLLBACK = "ROLLBACK"
    DEMOTE = "DEMOTE"
    RETIRE = "RETIRE"
    UNDO = "UNDO"
    RESTORE = "RESTORE"
    FREEZE = "FREEZE"
    UNFREEZE = "UNFREEZE"
    SAFE_HOLD = "SAFE_HOLD"
    SAFE_CLEAR = "SAFE_CLEAR"
    PIN = "PIN"
    UNPIN = "UNPIN"
    EXPIRE = "EXPIRE"


class ReasonCode(StrEnum):
    DECAY_THROTTLE = "DECAY_THROTTLE"
    DECAY_OFF = "DECAY_OFF"
    FAST_BREAK_OFF = "FAST_BREAK_OFF"
    RECOVERY_PROBATION = "RECOVERY_PROBATION"
    PROBATION_PASSED = "PROBATION_PASSED"
    PARAM_STEP_PROMOTED = "PARAM_STEP_PROMOTED"
    ROLLBACK_PAIRED = "ROLLBACK_PAIRED"
    ROLLBACK_CUSUM = "ROLLBACK_CUSUM"
    ROLLBACK_INCIDENT = "ROLLBACK_INCIDENT"
    ROLLBACK_TRIP = "ROLLBACK_TRIP"
    ROLLBACK_RUNAWAY = "ROLLBACK_RUNAWAY"
    REGIME_DOWN = "REGIME_DOWN"
    REGIME_UP = "REGIME_UP"
    EXEC_THROTTLE = "EXEC_THROTTLE"
    SYMBOL_THROTTLE = "SYMBOL_THROTTLE"
    COST_MODEL_RAISE = "COST_MODEL_RAISE"
    COST_MODEL_LOWER = "COST_MODEL_LOWER"
    WEIGHT_SNAPSHOT = "WEIGHT_SNAPSHOT"
    WEIGHT_SKILL_ALARM = "WEIGHT_SKILL_ALARM"
    CALIBRATION_MAP = "CALIBRATION_MAP"
    ROUTING_REORDER = "ROUTING_REORDER"
    DEBATE_LOWERED = "DEBATE_LOWERED"
    STRATEGY_PROMOTED = "STRATEGY_PROMOTED"
    STRATEGY_DEMOTED = "STRATEGY_DEMOTED"
    STRATEGY_RETIRED = "STRATEGY_RETIRED"
    USER_FREEZE = "USER_FREEZE"
    USER_UNFREEZE = "USER_UNFREEZE"
    USER_UNDO = "USER_UNDO"
    USER_RESTORE = "USER_RESTORE"
    USER_PIN = "USER_PIN"
    SAFE_HOLD = "SAFE_HOLD"


@dataclass(frozen=True, slots=True)
class ReasonWording:
    en: str
    ar: str


REASON_WORDING: Final[Mapping[ReasonCode, ReasonWording]] = MappingProxyType({
    ReasonCode.DECAY_THROTTLE: ReasonWording("Throttle after measured decay", "\u062a\u062e\u0641\u064a\u0636 \u0628\u0639\u062f \u062a\u0631\u0627\u062c\u0639 \u0645\u0642\u0627\u0633"),
    ReasonCode.DECAY_OFF: ReasonWording("Disable after measured decay", "\u0625\u064a\u0642\u0627\u0641 \u0628\u0639\u062f \u062a\u0631\u0627\u062c\u0639 \u0645\u0642\u0627\u0633"),
    ReasonCode.FAST_BREAK_OFF: ReasonWording("Disable after a fast break alarm", "\u0625\u064a\u0642\u0627\u0641 \u0628\u0639\u062f \u0625\u0646\u0630\u0627\u0631 \u062a\u0631\u0627\u062c\u0639 \u0633\u0631\u064a\u0639"),
    ReasonCode.RECOVERY_PROBATION: ReasonWording("Recovery enters probation", "\u0627\u0644\u062a\u0639\u0627\u0641\u064a \u064a\u062f\u062e\u0644 \u0641\u062a\u0631\u0629 \u0627\u0644\u0627\u062e\u062a\u0628\u0627\u0631"),
    ReasonCode.PROBATION_PASSED: ReasonWording("Probation evidence passed", "\u0646\u062c\u0627\u062d \u062f\u0644\u064a\u0644 \u0641\u062a\u0631\u0629 \u0627\u0644\u0627\u062e\u062a\u0628\u0627\u0631"),
    ReasonCode.PARAM_STEP_PROMOTED: ReasonWording("Promote an evidenced parameter step", "\u062a\u0631\u0642\u064a\u0629 \u062e\u0637\u0648\u0629 \u0645\u0639\u0627\u0645\u0644 \u0645\u062b\u0628\u062a\u0629"),
    ReasonCode.ROLLBACK_PAIRED: ReasonWording("Rollback after paired evidence", "\u062a\u0631\u0627\u062c\u0639 \u0628\u0646\u0627\u0621 \u0639\u0644\u0649 \u062f\u0644\u064a\u0644 \u0645\u0642\u0627\u0631\u0646"),
    ReasonCode.ROLLBACK_CUSUM: ReasonWording("Rollback after a CUSUM alarm", "\u062a\u0631\u0627\u062c\u0639 \u0628\u0639\u062f \u0625\u0646\u0630\u0627\u0631 \u062a\u0631\u0627\u0643\u0645\u064a"),
    ReasonCode.ROLLBACK_INCIDENT: ReasonWording("Rollback after an execution incident", "\u062a\u0631\u0627\u062c\u0639 \u0628\u0639\u062f \u062d\u0627\u062f\u062b \u062a\u0646\u0641\u064a\u0630"),
    ReasonCode.ROLLBACK_TRIP: ReasonWording("Rollback after a safety trip", "\u062a\u0631\u0627\u062c\u0639 \u0628\u0639\u062f \u062a\u0648\u0642\u0641 \u0623\u0645\u0627\u0646"),
    ReasonCode.ROLLBACK_RUNAWAY: ReasonWording("Rollback after a runaway alarm", "\u062a\u0631\u0627\u062c\u0639 \u0628\u0639\u062f \u0625\u0646\u0630\u0627\u0631 \u0627\u0646\u0641\u0644\u0627\u062a"),
    ReasonCode.REGIME_DOWN: ReasonWording("Lower a regime preference", "\u062e\u0641\u0636 \u062a\u0641\u0636\u064a\u0644 \u062d\u0627\u0644\u0629 \u0627\u0644\u0633\u0648\u0642"),
    ReasonCode.REGIME_UP: ReasonWording("Raise an evidenced regime preference", "\u0631\u0641\u0639 \u062a\u0641\u0636\u064a\u0644 \u062d\u0627\u0644\u0629 \u0633\u0648\u0642 \u0645\u062b\u0628\u062a"),
    ReasonCode.EXEC_THROTTLE: ReasonWording("Throttle after execution deterioration", "\u062a\u062e\u0641\u064a\u0636 \u0628\u0639\u062f \u062a\u062f\u0647\u0648\u0631 \u0627\u0644\u062a\u0646\u0641\u064a\u0630"),
    ReasonCode.SYMBOL_THROTTLE: ReasonWording("Temporarily throttle a symbol", "\u062a\u062e\u0641\u064a\u0636 \u0645\u0624\u0642\u062a \u0644\u0631\u0645\u0632"),
    ReasonCode.COST_MODEL_RAISE: ReasonWording("Raise measured execution costs", "\u0631\u0641\u0639 \u062a\u0643\u0627\u0644\u064a\u0641 \u0627\u0644\u062a\u0646\u0641\u064a\u0630 \u0627\u0644\u0645\u0642\u0627\u0633\u0629"),
    ReasonCode.COST_MODEL_LOWER: ReasonWording("Lower costs after qualifying evidence", "\u062e\u0641\u0636 \u0627\u0644\u062a\u0643\u0627\u0644\u064a\u0641 \u0628\u0639\u062f \u062f\u0644\u064a\u0644 \u0645\u0624\u0647\u0644"),
    ReasonCode.WEIGHT_SNAPSHOT: ReasonWording("Publish a brain weight snapshot", "\u0646\u0634\u0631 \u0644\u0642\u0637\u0629 \u0623\u0648\u0632\u0627\u0646 \u0627\u0644\u0639\u0642\u0648\u0644"),
    ReasonCode.WEIGHT_SKILL_ALARM: ReasonWording("Brain skill alarm", "\u0625\u0646\u0630\u0627\u0631 \u0643\u0641\u0627\u0621\u0629 \u0639\u0642\u0644"),
    ReasonCode.CALIBRATION_MAP: ReasonWording("Publish a calibration map", "\u0646\u0634\u0631 \u062e\u0631\u064a\u0637\u0629 \u0645\u0639\u0627\u064a\u0631\u0629"),
    ReasonCode.ROUTING_REORDER: ReasonWording("Reorder eligible brain routing", "\u0625\u0639\u0627\u062f\u0629 \u062a\u0631\u062a\u064a\u0628 \u0645\u0633\u0627\u0631\u0627\u062a \u0627\u0644\u0639\u0642\u0648\u0644 \u0627\u0644\u0645\u0624\u0647\u0644\u0629"),
    ReasonCode.DEBATE_LOWERED: ReasonWording("Lower the debate budget", "\u062e\u0641\u0636 \u0645\u064a\u0632\u0627\u0646\u064a\u0629 \u0627\u0644\u0646\u0642\u0627\u0634"),
    ReasonCode.STRATEGY_PROMOTED: ReasonWording("Promote a qualifying strategy version", "\u062a\u0631\u0642\u064a\u0629 \u0646\u0633\u062e\u0629 \u0627\u0633\u062a\u0631\u0627\u062a\u064a\u062c\u064a\u0629 \u0645\u0624\u0647\u0644\u0629"),
    ReasonCode.STRATEGY_DEMOTED: ReasonWording("Demote a strategy version", "\u062e\u0641\u0636 \u0646\u0633\u062e\u0629 \u0627\u0633\u062a\u0631\u0627\u062a\u064a\u062c\u064a\u0629"),
    ReasonCode.STRATEGY_RETIRED: ReasonWording("Retire a strategy lineage", "\u062a\u0642\u0627\u0639\u062f \u0633\u0644\u0627\u0644\u0629 \u0627\u0633\u062a\u0631\u0627\u062a\u064a\u062c\u064a\u0629"),
    ReasonCode.USER_FREEZE: ReasonWording("User requested freeze", "\u062a\u062c\u0645\u064a\u062f \u0628\u0637\u0644\u0628 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645"),
    ReasonCode.USER_UNFREEZE: ReasonWording("User requested unfreeze", "\u0625\u0644\u063a\u0627\u0621 \u0627\u0644\u062a\u062c\u0645\u064a\u062f \u0628\u0637\u0644\u0628 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645"),
    ReasonCode.USER_UNDO: ReasonWording("User requested undo", "\u062a\u0631\u0627\u062c\u0639 \u0628\u0637\u0644\u0628 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645"),
    ReasonCode.USER_RESTORE: ReasonWording("User requested restore", "\u0627\u0633\u062a\u0639\u0627\u062f\u0629 \u0628\u0637\u0644\u0628 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645"),
    ReasonCode.USER_PIN: ReasonWording("User pinned a version", "\u062a\u062b\u0628\u064a\u062a \u0646\u0633\u062e\u0629 \u0628\u0637\u0644\u0628 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645"),
    ReasonCode.SAFE_HOLD: ReasonWording("Hold changes for safety", "\u062a\u0639\u0644\u064a\u0642 \u0627\u0644\u062a\u063a\u064a\u064a\u0631\u0627\u062a \u0644\u0644\u0623\u0645\u0627\u0646"),
})


def reason_wording(code: ReasonCode) -> ReasonWording:
    if type(code) is not ReasonCode:
        raise TypeError("a native closed learning reason code is required")
    return REASON_WORDING[code]
