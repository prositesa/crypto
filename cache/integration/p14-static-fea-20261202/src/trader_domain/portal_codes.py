"""Fixed portal text for native and documented reason codes, with no runtime I/O.

``RiskCode``, ``CashMarginRefusal`` and ``MissReason`` are native emitters. ``ReasonCode``
is the closed LE0 vocabulary documented in .cache/learning-design/PLAN.md:856-861,
represented here only for the FN0 display contract; this is not an implementation of
learn_vocab or LE0 itself.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.risk_cash import CashMarginRefusal
from trader_domain.risk_codes import RiskCode
from trader_domain.scan_vocab import MissReason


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


def _text(value: object, language: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{language} text must be a string")
    if not value or value.strip() != value or not value.isprintable():
        raise ValueError(f"{language} text must be non-empty, trimmed and printable")
    if any(character in value for character in ("\r", "\n", "{", "}", "\u202a", "\u202c")):
        raise ValueError(f"{language} text must be fixed single-line text")
    return value


@dataclass(frozen=True, slots=True)
class CodeText:
    ar: str
    en: str

    def __post_init__(self) -> None:
        arabic = _text(self.ar, "Arabic")
        english = _text(self.en, "English")
        if not any("\u0600" <= character <= "\u06ff" for character in arabic):
            raise ValueError("Arabic text must contain Arabic letters")
        if not english.isascii() or not any(character.isalpha() for character in english):
            raise ValueError("English text must contain ASCII letters")


_RISK_ARABIC: Final = MappingProxyType(
    {
        RiskCode.STALE_MARKET_DATA: "بيانات السوق لهذا الرمز ليست حديثة بما يكفي للتداول.",
        RiskCode.INVALID_PRICE: "أحد أسعار هذا الرمز لم يجتز فحوص السلامة.",
        RiskCode.MISSING_ORDER_BOOK: "دفتر أوامر هذا الرمز غير متاح.",
        RiskCode.ABNORMAL_LATENCY: "الاتصال بالمنصة بطيء أكثر مما يسمح به للتداول.",
        RiskCode.EXCHANGE_INCONSISTENT: "إجابات المنصة غير متسقة.",
        RiskCode.EXCHANGE_DEGRADED: "المنصة أو الحساب مقيّد أو في حالة تدهور.",
        RiskCode.NETWORK_DOWN: "الاتصال الشبكي بالمنصة منقطع.",
        RiskCode.RECONCILIATION_PENDING: "الحساب لم يُطابَق مع المنصة بعد.",
        RiskCode.RECONCILIATION_FAILED: "تعذّرت مطابقة الحساب مع المنصة.",
        RiskCode.UNKNOWN_POSITION_STATE: "حالة الصفقة غير معروفة.",
        RiskCode.SYMBOL_REDUCE_ONLY: "هذا الرمز يقبل أوامر التخفيض فقط.",
        RiskCode.CLOCK_SKEW: "فرق التوقيت مع المنصة أكبر من الحد المسموح.",
        RiskCode.DB_CORRUPTION: "قاعدة البيانات لم تجتز فحص السلامة.",
        RiskCode.AUDIT_UNWRITABLE: "تعذّرت كتابة سجل التدقيق.",
        RiskCode.WITHDRAWAL_PERMISSION_DETECTED: "مفتاح المنصة يملك صلاحية سحب.",
        RiskCode.AI_UNAVAILABLE: "عدد مزوّدي الذكاء المتاحين غير كافٍ.",
        RiskCode.MALFORMED_AI_RESPONSE: "استجابة الذكاء غير صالحة البنية.",
        RiskCode.LIVE_NOT_AUTHORIZED: "التداول الحقيقي غير مصرّح.",
        RiskCode.LIMIT_LEVERAGE: "حد الرافعة المالية مطبَّق.",
        RiskCode.LIMIT_POSITION_NOTIONAL: "حد القيمة الاسمية للصفقة مطبَّق.",
        RiskCode.LIMIT_ACCOUNT_EXPOSURE: "حد انكشاف الحساب مطبَّق.",
        RiskCode.LIMIT_RISK_PER_TRADE: "حد المخاطرة لكل صفقة مطبَّق.",
        RiskCode.LIMIT_DAILY_LOSS: "بلغ حد الخسارة اليومية؛ تنتظر الإدخالات يومًا جديدًا.",
        RiskCode.LIMIT_DRAWDOWN: "بلغ حد التراجع في رأس المال.",
        RiskCode.LIMIT_OPEN_POSITIONS: "بلغ حد الصفقات المفتوحة.",
        RiskCode.LIMIT_CORRELATION: "حد مخاطرة المجموعة المترابطة مطبَّق.",
        RiskCode.LIMIT_LIQUIDATION_BUFFER: "سعر التصفية سيكون قريبًا أكثر مما يسمح به.",
        RiskCode.LIMIT_OPEN_RISK: "حد المخاطرة المفتوحة مطبَّق.",
        RiskCode.LIMIT_STAGE_ALLOCATION: "تخصيص رأس المال للمرحلة الحقيقية مطبَّق.",
        RiskCode.INSUFFICIENT_MARGIN: "مجمع الهامش لا يحتوي هامشًا حرًّا كافيًا.",
        RiskCode.POSITION_CONFLICT: (
            "توجد صفقة أو إدخال على هذا الرمز؛ استخدم الإضافة أو أغلق الصفقة أولًا."
        ),
        RiskCode.STOP_ALREADY_CROSSED: "تجاوز السعر وقف الخسارة؛ أغلق الصفقة بدلًا من الإدخال.",
        RiskCode.NO_STOP: "وقف الخسارة إلزامي.",
        RiskCode.STOP_WRONG_SIDE: "يجب أن يقع وقف الخسارة في جهة الخسارة من السعر.",
        RiskCode.STOP_BEYOND_LIQUIDATION: "يجب أن ينطلق وقف الخسارة قبل التصفية.",
        RiskCode.REDUCE_ONLY_REQUIRED: "لا يصح هنا إلا أمر يخفّض الصفقة.",
        RiskCode.SYMBOL_NOT_ACTIVE: "هذا الرمز غير متاح للتداول.",
        RiskCode.SIZE_BELOW_MINIMUM: "الكمية أقل من الحد الأدنى للمنصة.",
        RiskCode.SIZE_CLIPPED: "خُفّضت الكمية لتتوافق مع الحدود.",
        RiskCode.INV_NO_MARTINGALE: "أحد ثوابت السلامة يمنع تحديد هذه الكمية.",
        RiskCode.INV_LOSS_CHASING: "أحد ثوابت السلامة يمنع تحديد هذه الكمية.",
        RiskCode.DUPLICATE_INTENT: "هذا الطلب موجود؛ تُعرض حالته الحالية.",
        RiskCode.STALE_INTENT: "طلب التداول قديم أكثر مما يسمح به.",
        RiskCode.CALC_FAILURE: "تعذّر حساب المخاطرة؛ يُعامل الطلب كمرفوض.",
        RiskCode.LIMIT_CVAR: "حد خسارة ذيل المحفظة مطبَّق.",
        RiskCode.LIMIT_STRESS_LOSS: "حد خسارة اختبار الضغط مطبَّق.",
        RiskCode.LIMIT_FAMILY: "حد مخاطرة فئة العقود مطبَّق.",
        RiskCode.LIMIT_SECTOR: "حد مخاطرة القطاع مطبَّق.",
        RiskCode.LIMIT_UNDERLYING: "حد القيمة الاسمية للأصل الأساسي مطبَّق.",
        RiskCode.LIMIT_MARGIN_BUDGET: "حد ميزانية الهامش مطبَّق.",
        RiskCode.LIMIT_LOSS_VELOCITY: "تراكمت الخسائر بسرعة؛ أُوقفت الإدخالات.",
        RiskCode.LIMIT_CONSECUTIVE_LOSSES: "تتابعت خسائر كثيرة؛ أُوقفت الإدخالات.",
        RiskCode.STOP_TOO_TIGHT: "وقف الخسارة قريب جدًا من الإدخال قياسًا إلى التكاليف والضوضاء.",
        RiskCode.STATS_UNAVAILABLE: "إحصاءات التقلب أو الارتباط غير متاحة.",
        RiskCode.KELLY_NO_EDGE: "لا توجد أفضلية مثبتة لهذه الاستراتيجية بعد.",
        RiskCode.KILL_SWITCH_ACTIVE: "مفتاح الإيقاف مفعّل؛ أُوقفت الإدخالات.",
        RiskCode.DELIVERY_TOO_CLOSE: "موعد تسليم العقد قريب جدًا.",
        RiskCode.SESSION_CLOSED: "سوق الأصل الأساسي مغلق أو يقترب من الإغلاق.",
        RiskCode.FAMILY_NOT_ALLOWED: "فئة العقود هذه غير مسموحة.",
        RiskCode.ACCOUNT_MODE_UNSUPPORTED: "وضع الحساب هذا غير مدعوم.",
        RiskCode.STATE_NOT_RESTORED: "حالة المخاطرة لم تُستعد بعد.",
        RiskCode.PRICE_OUT_OF_BAND: "سعر الأمر خارج النطاق المسموح.",
        RiskCode.TAKE_PROFIT_WRONG_SIDE: "يجب أن يقع جني الربح في جهة الربح.",
        RiskCode.LIQUIDITY_UNKNOWN: "سيولة هذا الرمز غير معروفة.",
        RiskCode.VOLUME_TOO_LOW: "حجم تداول هذا الرمز منخفض جدًا لهذه الكمية.",
        RiskCode.SPREAD_TOO_WIDE: "فارق سعري هذا الرمز واسع جدًا.",
        RiskCode.DEPTH_TOO_THIN: "عمق دفتر الأوامر الظاهر غير كافٍ لهذه الكمية.",
        RiskCode.LISTING_COOLDOWN: "هذا الرمز مدرج منذ مدة قصيرة جدًا.",
        RiskCode.NO_BRAIN_AUTHORITY: "لا يوجد قرار صالح من العقول يغطي هذا الإدخال.",
        RiskCode.STAGE_NOT_ELIGIBLE: "الاستراتيجية غير مؤهلة لهذا الدفتر.",
        RiskCode.BOOK_DISABLED: "هذا الدفتر معطّل.",
        RiskCode.INTERNAL_FAULT: "حدث خلل داخلي.",
        RiskCode.CONFIG_INVALID: "الإعدادات غير صالحة.",
        RiskCode.CLASS_VIOLATION: "لا يجوز لهذا الفاعل تغيير هذا الإعداد.",
        RiskCode.AUDIT_WRITE_FAILED: "تعذّرت كتابة سجل التدقيق؛ لم يُنفَّذ شيء.",
        RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE: (
            "هذه العملة مفتوحة أو عاملة على منصة أخرى؛ رهان واحد لكل عملة."
        ),
        RiskCode.VENUE_NOT_ACTIVE: "هذه المنصة غير نشطة للإدخالات الجديدة.",
        RiskCode.VENUE_HALTED: "هذه المنصة موقوفة وتنتظر المستخدم.",
        RiskCode.VENUE_MISMATCH: "هذه الصفقة تخص منصة أو قطاع إدراج آخر.",
        RiskCode.INSTRUMENT_UNMAPPED: "هذه الأداة لا تملك ربطًا مؤكدًا بعملة.",
        RiskCode.ROUTE_NO_ELIGIBLE_VENUE: "لا توجد منصة مؤهلة لهذا الإدخال.",
        RiskCode.ROUTE_DISLOCATED: "سعر هذه المنصة بعيد جدًا عن سعر الإشارة.",
        RiskCode.VENUE_STATE_UNKNOWN: "حالة حساب هذه المنصة غير معروفة.",
        RiskCode.GUARD_UNAVAILABLE: "لقطة الحارس غير متاحة أو قديمة.",
        RiskCode.GUARD_BLOCKED: "الحارس يمنع الإدخالات الجديدة.",
        RiskCode.CEILING_HEADROOM: "حد المساحة المتاحة الذي يفرضه الحارس مطبَّق.",
        RiskCode.LIMIT_COIN_COLLATERAL: "حد مخصص الضمان المنفصل بالعملة مطبَّق.",
        RiskCode.SETTLEMENT_BASIS_EXTREME: (
            "فرق سعري الدولار وUSDT كبير جدًا لإدخال جديد على هذه المنصة."
        ),
        RiskCode.SETTLEMENT_FX_UNKNOWN: "سعر USDT بالدولار غير حديث؛ تنتظر هذه الإدخالات.",
        RiskCode.SETTLEMENT_BASIS_TWO_LEG: (
            "فرق سعري الدولار وUSDT كبير جدًا لخطة جديدة مختلطة التسوية."
        ),
        RiskCode.INSTRUMENT_DISLOCATED: "المنصة تُبلغ عن اضطراب سعري في هذه الأداة.",
        RiskCode.VENUE_POSITION_CAP: "حد الصفقات أو الفائدة المفتوحة للمنصة مطبَّق.",
        RiskCode.SYMBOL_LOCKED_MANUAL: "الرمز مقفل بقرار من المستخدم.",
        RiskCode.STOP_LOOSENING_REFUSED: "تخفيف الحماية مرفوض.",
        RiskCode.MISSING_PROTECTION: "الصفقة لا تملك حماية موثّقة.",
        RiskCode.SYMBOL_FROZEN: "الرمز مجمّد لإجراء المطابقة.",
        RiskCode.STOP_LIVE_ACTIVE: "حالة إيقاف التداول الحقيقي تمنع الإدخالات الجديدة.",
        RiskCode.EMERGENCY_ACTIVE: "وضع الطوارئ يمنع الإدخالات الجديدة.",
        RiskCode.EXCESSIVE_SLIPPAGE: "تجاوز الانزلاق السعري الحد المسموح.",
        RiskCode.REJECTED_FILTER: "المنصة رفضت معاملًا أو مرشحًا في الطلب.",
        RiskCode.REJECTED_MARGIN: "المنصة رفضت الهامش المتاح.",
        RiskCode.REJECTED_REDUCE_ONLY: "المنصة رفضت طلب التخفيض فقط.",
        RiskCode.REJECTED_OTHER: "المنصة رفضت الطلب رفضًا نهائيًا.",
        RiskCode.RETRYABLE_FAILURE: "المنصة أبلغت أن الطلب لم ينجح.",
        RiskCode.RATE_LIMITED: "حد معدل طلبات المنصة مطبَّق.",
        RiskCode.AUTH_OR_CLOCK: "المنصة رفضت المصادقة أو توقيت الطلب.",
        RiskCode.STATE_CONFLICT: "حالة المنصة تحتاج إلى مطابقة.",
        RiskCode.INDETERMINATE: "لا يُعرف ما إذا كان الطلب قد نُفّذ.",
        RiskCode.SYMBOL_RESTRICTED: "المنصة تقيّد هذا الرمز.",
        RiskCode.ACCOUNT_RESTRICTED: "المنصة تقيّد هذا الحساب.",
        RiskCode.WIND_DOWN_REDUCE_ONLY: "وضع الإنهاء التدريجي يسمح بالتخفيض فقط.",
        RiskCode.GATE_REFUSED: "الحارس رفض الطلب قبل إرساله.",
        RiskCode.GATE_DOWN: "بوابة التوقيع غير متاحة.",
        RiskCode.SAFEBOX_KEY_MISSING: "الصندوق الآمن لا يملك مفتاحًا نشطًا لهذه المنصة.",
        RiskCode.GUARD_BACKSTOP: "الحارس وفّر حدًّا احتياطيًا موثّقًا.",
        RiskCode.RELAY_PATH: "يُعرض مسار ترحيل التنفيذ.",
    }
)

_MISS_TEXT: Final = MappingProxyType(
    {
        MissReason.NOT_ARMED: CodeText("الرمز غير مسلّح.", "The symbol is not armed."),
        MissReason.ARMING_EXPIRED: CodeText("انتهت صلاحية التسليح.", "The arming has expired."),
        MissReason.NO_AUTHORITY: CodeText(
            "لا توجد صلاحية تداول صالحة.", "No valid trading authority exists."
        ),
        MissReason.AI_UNAVAILABLE: CodeText(
            "مزوّدو الذكاء غير متاحين.", "AI providers are unavailable."
        ),
        MissReason.QUOTA: CodeText(
            "حصة مزوّد الذكاء مستنفدة.", "The AI provider quota is exhausted."
        ),
        MissReason.NOT_SHORTLISTED: CodeText(
            "لم يدخل الرمز القائمة المختصرة.", "The symbol was not shortlisted."
        ),
        MissReason.NOT_HOT: CodeText(
            "الرمز لم يستوف شروط النشاط.", "The symbol did not meet the activity criteria."
        ),
        MissReason.NO_BOOK: CodeText("دفتر الأوامر غير متاح.", "The order book is unavailable."),
        MissReason.DATA_QUALITY: CodeText(
            "جودة البيانات غير كافية.", "Data quality is insufficient."
        ),
        MissReason.DATA_GAP: CodeText("توجد فجوة في البيانات.", "There is a data gap."),
        MissReason.SCOUT_DOWN: CodeText(
            "خدمة الاستكشاف غير متاحة.", "The scout service is unavailable."
        ),
        MissReason.ROUTER_DOWN: CodeText("الراوتر متوقف.", "The router is down."),
        MissReason.UNDETECTED: CodeText(
            "لم تُكتشف الفرصة في وقتها.", "The opportunity was not detected in time."
        ),
        MissReason.BELOW_VOLUME_FLOOR: CodeText(
            "حجم التداول دون الحد الأدنى.", "Volume is below the required floor."
        ),
        MissReason.SPREAD: CodeText("الفارق السعري تجاوز الحد.", "The spread exceeded the limit."),
        MissReason.LISTING_COOLDOWN: CodeText(
            "فترة الانتظار بعد الإدراج لم تنتهِ.", "The post-listing cooldown is active."
        ),
        MissReason.SESSION_CLOSED: CodeText("جلسة السوق مغلقة.", "The market session is closed."),
        MissReason.BTC_SHOCK_VETO: CodeText(
            "مانع صدمة بيتكوين أوقف الدخول.", "The BTC shock veto blocked entry."
        ),
        MissReason.REGIME_BLOCK: CodeText(
            "حالة السوق تمنع الدخول.", "The market regime blocks entry."
        ),
        MissReason.LINEAGE_OFF: CodeText(
            "سلالة الاستراتيجية معطّلة.", "The strategy lineage is disabled."
        ),
        MissReason.STAGE_SIMULATION: CodeText(
            "الاستراتيجية ما زالت في المحاكاة.", "The strategy remains in simulation."
        ),
        MissReason.COST_GATE: CodeText(
            "لم تجتز الفرصة حد التكلفة.", "The opportunity did not pass the cost gate."
        ),
        MissReason.RISK_REJECTED: CodeText(
            "محرك المخاطرة رفض الطلب.", "The risk engine rejected the request."
        ),
        MissReason.FAST_BUDGET: CodeText(
            "ميزانية المسار السريع غير كافية.", "The fast-path budget is insufficient."
        ),
        MissReason.SLIPPAGE_CAP: CodeText(
            "تجاوز الانزلاق السعري الحد.", "Slippage exceeded the cap."
        ),
        MissReason.IOC_NOT_FILLED: CodeText("لم يُنفَّذ أمر IOC.", "The IOC order was not filled."),
        MissReason.LATE: CodeText("وصل القرار متأخرًا.", "The decision arrived too late."),
        MissReason.CAPACITY: CodeText(
            "السعة المتاحة غير كافية.", "Available capacity is insufficient."
        ),
        MissReason.ALGO_SLOTS: CodeText(
            "لا تتوفر خانة للأوامر الخوارزمية.", "No algorithmic order slot is available."
        ),
        MissReason.MANUAL_LOCK: CodeText(
            "الرمز مقفل بقرار من المستخدم.", "The symbol is locked by the user."
        ),
        MissReason.POSITION_CONFLICT: CodeText(
            "توجد صفقة متعارضة.", "A conflicting position exists."
        ),
        MissReason.MAX_POSITIONS: CodeText(
            "بلغ الحد الأقصى للصفقات.", "The maximum position count is reached."
        ),
        MissReason.NO_ROUTE: CodeText("لا يوجد مسار منصة مؤهل.", "No eligible venue route exists."),
        MissReason.GATE_REFUSED: CodeText(
            "بوابة التوقيع رفضت الطلب.", "The signing gate refused the request."
        ),
        MissReason.GUARD_BLOCKED: CodeText("الحارس منع الطلب.", "The guard blocked the request."),
    }
)


_LEARN_TEXT: Final = MappingProxyType(
    {
        ReasonCode.DECAY_THROTTLE: CodeText(
            "خُفّض التعلّم بعد تدهور الأداء.",
            "Learning is throttled after performance decay.",
        ),
        ReasonCode.DECAY_OFF: CodeText(
            "توقّف التعلّم بعد استمرار تدهور الأداء.",
            "Learning is disabled after sustained performance decay.",
        ),
        ReasonCode.FAST_BREAK_OFF: CodeText(
            "أوقف كاشف الكسر السريع التعلّم.",
            "Learning is disabled by the fast-break detector.",
        ),
        ReasonCode.RECOVERY_PROBATION: CodeText(
            "استرداد التعلّم تحت المراقبة الاختبارية.",
            "Learning recovery is on probation.",
        ),
        ReasonCode.PROBATION_PASSED: CodeText(
            "اجتاز التعلّم فترة المراقبة الاختبارية.",
            "The learning probation has passed.",
        ),
        ReasonCode.PARAM_STEP_PROMOTED: CodeText(
            "رُقّيت خطوة محدودة من المعاملات.",
            "A bounded parameter step was promoted.",
        ),
        ReasonCode.ROLLBACK_PAIRED: CodeText(
            "طُبّق تراجع مزدوج موثّق.", "A paired rollback was applied."
        ),
        ReasonCode.ROLLBACK_CUSUM: CodeText(
            "أدى إنذار انحراف CUSUM إلى التراجع.",
            "A CUSUM drift alarm triggered a rollback.",
        ),
        ReasonCode.ROLLBACK_INCIDENT: CodeText(
            "أدت حادثة إلى التراجع.", "An incident triggered a rollback."
        ),
        ReasonCode.ROLLBACK_TRIP: CodeText(
            "أدى شرط أمان إلى التراجع.", "A safety trip triggered a rollback."
        ),
        ReasonCode.ROLLBACK_RUNAWAY: CodeText(
            "أدى سلوك خارج السيطرة إلى التراجع.",
            "Runaway behavior triggered a rollback.",
        ),
        ReasonCode.REGIME_DOWN: CodeText(
            "خُفّضت الاستراتيجية بسبب تغيّر نظام السوق سلبًا.",
            "The strategy was demoted because the regime changed adversely.",
        ),
        ReasonCode.REGIME_UP: CodeText(
            "رُقّيت الاستراتيجية بعد تحسّن نظام السوق.",
            "The strategy was promoted after a favorable regime change.",
        ),
        ReasonCode.EXEC_THROTTLE: CodeText(
            "أدت جودة التنفيذ إلى خفض النشاط.",
            "Execution quality caused a throttle.",
        ),
        ReasonCode.SYMBOL_THROTTLE: CodeText("خُفّض نشاط الرمز.", "The symbol was throttled."),
        ReasonCode.COST_MODEL_RAISE: CodeText("رُفع نموذج التكلفة.", "The cost model was raised."),
        ReasonCode.COST_MODEL_LOWER: CodeText("خُفّض نموذج التكلفة.", "The cost model was lowered."),
        ReasonCode.WEIGHT_SNAPSHOT: CodeText(
            "سُجّلت لقطة للأوزان.", "A weight snapshot was recorded."
        ),
        ReasonCode.WEIGHT_SKILL_ALARM: CodeText(
            "غيّر إنذار مهارة العقل وزنه.",
            "A brain-skill alarm changed the weight.",
        ),
        ReasonCode.CALIBRATION_MAP: CodeText(
            "سُجّلت خريطة المعايرة.", "A calibration map was recorded."
        ),
        ReasonCode.ROUTING_REORDER: CodeText(
            "أُعيد ترتيب توجيه المزوّدين.", "Provider routing was reordered."
        ),
        ReasonCode.DEBATE_LOWERED: CodeText("خُفّض تأثير النقاش.", "Debate influence was lowered."),
        ReasonCode.STRATEGY_PROMOTED: CodeText("رُقّيت الاستراتيجية.", "The strategy was promoted."),
        ReasonCode.STRATEGY_DEMOTED: CodeText("خُفّضت الاستراتيجية.", "The strategy was demoted."),
        ReasonCode.STRATEGY_RETIRED: CodeText(
            "أُخرجت الاستراتيجية من الخدمة.", "The strategy was retired."
        ),
        ReasonCode.USER_FREEZE: CodeText("جمّد المستخدم التعلّم.", "The user froze learning."),
        ReasonCode.USER_UNFREEZE: CodeText(
            "ألغى المستخدم تجميد التعلّم.", "The user unfroze learning."
        ),
        ReasonCode.USER_UNDO: CodeText(
            "تراجع المستخدم عن تغيير تعلّمي.", "The user undid a learning change."
        ),
        ReasonCode.USER_RESTORE: CodeText(
            "استعاد المستخدم حالة تعلّمية.", "The user restored a learning state."
        ),
        ReasonCode.USER_PIN: CodeText(
            "ثبّت المستخدم حالة تعلّمية.", "The user pinned a learning state."
        ),
        ReasonCode.SAFE_HOLD: CodeText(
            "دخل التعلّم حالة الاحتجاز الآمن.", "Learning entered a safe hold."
        ),
    }
)


_CASH_TEXT: Final = MappingProxyType(
    {
        CashMarginRefusal.SPOT_SHORT_NEEDS_MARGIN: CodeText(
            "البيع على المكشوف في السوق الفوري يتطلب منتج هامش.",
            "Short selling on spot requires a margin product.",
        ),
        CashMarginRefusal.INVENTORY_NOT_OWNED: CodeText(
            "الكمية المطلوب بيعها تتجاوز المخزون المملوك للبوت المتاح.",
            "The sale exceeds the bot-owned inventory available.",
        ),
        CashMarginRefusal.CASH_INSUFFICIENT: CodeText(
            "الرصيد النقدي المتاح في المجمع المخصص غير كافٍ.",
            "The designated cash pool is insufficient.",
        ),
        CashMarginRefusal.LIMIT_INVENTORY: CodeText(
            "حد المخزون المملوك للبوت مطبَّق.", "The bot inventory cap is applied."
        ),
        CashMarginRefusal.LIMIT_RISK_PER_TRADE: CodeText(
            ar=_RISK_ARABIC[RiskCode.LIMIT_RISK_PER_TRADE],
            en=RiskCode.LIMIT_RISK_PER_TRADE.message,
        ),
        CashMarginRefusal.MARGIN_NEEDS_STOP: CodeText(
            "وقف الخسارة إلزامي لكل إدخال هامش.",
            "A stop is mandatory for every margin entry.",
        ),
        CashMarginRefusal.BORROW_RATE_TOO_HIGH: CodeText(
            "معدل فائدة الاقتراض يتجاوز الحد المسموح.",
            "The borrow rate exceeds the configured ceiling.",
        ),
        CashMarginRefusal.LIMIT_LEVERAGE: CodeText(
            ar=_RISK_ARABIC[RiskCode.LIMIT_LEVERAGE], en=RiskCode.LIMIT_LEVERAGE.message
        ),
        CashMarginRefusal.LIMIT_LIQUIDATION_BUFFER: CodeText(
            ar=_RISK_ARABIC[RiskCode.LIMIT_LIQUIDATION_BUFFER],
            en=RiskCode.LIMIT_LIQUIDATION_BUFFER.message,
        ),
        CashMarginRefusal.LIMIT_LIABILITY: CodeText(
            "حد التزامات الهامش مطبَّق.", "The margin debt cap is applied."
        ),
        CashMarginRefusal.BORROW_UNAVAILABLE: CodeText(
            "الكمية المطلوبة للاقتراض غير متاحة.",
            "The required borrow amount is unavailable.",
        ),
    }
)


def _catalogue(
    risk_arabic: dict[RiskCode, str],
    cash_text: dict[CashMarginRefusal, CodeText],
    miss_text: dict[MissReason, CodeText],
    learn_text: dict[ReasonCode, CodeText],
) -> dict[str, CodeText]:
    if (
        set(risk_arabic) != set(RiskCode)
        or set(cash_text) != set(CashMarginRefusal)
        or set(miss_text) != set(MissReason)
        or set(learn_text) != set(ReasonCode)
    ):
        raise ValueError("code text coverage differs from required reason enums")
    rows = {code.value: CodeText(ar=risk_arabic[code], en=code.message) for code in RiskCode}
    for code, text in cash_text.items():
        if code.value in rows and rows[code.value] != text:
            raise ValueError("duplicate code text differs for one reason code")
        rows[code.value] = text
    rows.update({reason.value: text for reason, text in miss_text.items()})
    rows.update({reason.value: text for reason, text in learn_text.items()})
    return rows


CODE_TEXT: Final = MappingProxyType(
    _catalogue(dict(_RISK_ARABIC), dict(_CASH_TEXT), dict(_MISS_TEXT), dict(_LEARN_TEXT))
)
