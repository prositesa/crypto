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
    STAGE_PASS = "STAGE_PASS"  # noqa: S105 -- fixed stage enum value, not a credential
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


REASON_WORDING: Final[Mapping[ReasonCode, ReasonWording]] = MappingProxyType(
    {
        ReasonCode.DECAY_THROTTLE: ReasonWording(
            "Throttle after measured decay",
            "تخفيض بعد تراجع مقاس",
        ),
        ReasonCode.DECAY_OFF: ReasonWording(
            "Disable after measured decay",
            "إيقاف بعد تراجع مقاس",
        ),
        ReasonCode.FAST_BREAK_OFF: ReasonWording(
            "Disable after a fast break alarm",
            "إيقاف بعد إنذار تراجع سريع",
        ),
        ReasonCode.RECOVERY_PROBATION: ReasonWording(
            "Recovery enters probation",
            "التعافي يدخل فترة الاختبار",
        ),
        ReasonCode.PROBATION_PASSED: ReasonWording(
            "Probation evidence passed",
            "نجاح دليل فترة الاختبار",
        ),
        ReasonCode.PARAM_STEP_PROMOTED: ReasonWording(
            "Promote an evidenced parameter step",
            "ترقية خطوة معامل مثبتة",
        ),
        ReasonCode.ROLLBACK_PAIRED: ReasonWording(
            "Rollback after paired evidence",
            "تراجع بناء على دليل مقارن",
        ),
        ReasonCode.ROLLBACK_CUSUM: ReasonWording(
            "Rollback after a CUSUM alarm",
            "تراجع بعد إنذار تراكمي",
        ),
        ReasonCode.ROLLBACK_INCIDENT: ReasonWording(
            "Rollback after an execution incident",
            "تراجع بعد حادث تنفيذ",
        ),
        ReasonCode.ROLLBACK_TRIP: ReasonWording(
            "Rollback after a safety trip",
            "تراجع بعد توقف أمان",
        ),
        ReasonCode.ROLLBACK_RUNAWAY: ReasonWording(
            "Rollback after a runaway alarm",
            "تراجع بعد إنذار انفلات",
        ),
        ReasonCode.REGIME_DOWN: ReasonWording(
            "Lower a regime preference",
            "خفض تفضيل حالة السوق",
        ),
        ReasonCode.REGIME_UP: ReasonWording(
            "Raise an evidenced regime preference",
            "رفع تفضيل حالة سوق مثبت",
        ),
        ReasonCode.EXEC_THROTTLE: ReasonWording(
            "Throttle after execution deterioration",
            "تخفيض بعد تدهور التنفيذ",
        ),
        ReasonCode.SYMBOL_THROTTLE: ReasonWording(
            "Temporarily throttle a symbol",
            "تخفيض مؤقت لرمز",
        ),
        ReasonCode.COST_MODEL_RAISE: ReasonWording(
            "Raise measured execution costs",
            "رفع تكاليف التنفيذ المقاسة",
        ),
        ReasonCode.COST_MODEL_LOWER: ReasonWording(
            "Lower costs after qualifying evidence",
            "خفض التكاليف بعد دليل مؤهل",
        ),
        ReasonCode.WEIGHT_SNAPSHOT: ReasonWording(
            "Publish a brain weight snapshot",
            "نشر لقطة أوزان العقول",
        ),
        ReasonCode.WEIGHT_SKILL_ALARM: ReasonWording(
            "Brain skill alarm",
            "إنذار كفاءة عقل",
        ),
        ReasonCode.CALIBRATION_MAP: ReasonWording(
            "Publish a calibration map",
            "نشر خريطة معايرة",
        ),
        ReasonCode.ROUTING_REORDER: ReasonWording(
            "Reorder eligible brain routing",
            "إعادة ترتيب مسارات العقول المؤهلة",
        ),
        ReasonCode.DEBATE_LOWERED: ReasonWording(
            "Lower the debate budget",
            "خفض ميزانية النقاش",
        ),
        ReasonCode.STRATEGY_PROMOTED: ReasonWording(
            "Promote a qualifying strategy version",
            "ترقية نسخة استراتيجية مؤهلة",
        ),
        ReasonCode.STRATEGY_DEMOTED: ReasonWording(
            "Demote a strategy version",
            "خفض نسخة استراتيجية",
        ),
        ReasonCode.STRATEGY_RETIRED: ReasonWording(
            "Retire a strategy lineage",
            "تقاعد سلالة استراتيجية",
        ),
        ReasonCode.USER_FREEZE: ReasonWording(
            "User requested freeze",
            "تجميد بطلب المستخدم",
        ),
        ReasonCode.USER_UNFREEZE: ReasonWording(
            "User requested unfreeze",
            "إلغاء التجميد بطلب المستخدم",
        ),
        ReasonCode.USER_UNDO: ReasonWording(
            "User requested undo",
            "تراجع بطلب المستخدم",
        ),
        ReasonCode.USER_RESTORE: ReasonWording(
            "User requested restore",
            "استعادة بطلب المستخدم",
        ),
        ReasonCode.USER_PIN: ReasonWording(
            "User pinned a version",
            "تثبيت نسخة بطلب المستخدم",
        ),
        ReasonCode.SAFE_HOLD: ReasonWording(
            "Hold changes for safety",
            "تعليق التغييرات للأمان",
        ),
    }
)


def reason_wording(code: ReasonCode) -> ReasonWording:
    if type(code) is not ReasonCode:
        raise TypeError("a native closed learning reason code is required")
    return REASON_WORDING[code]
