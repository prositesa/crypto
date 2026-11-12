"""Fixed Arabic notification templates for FN12; pure L0 text, no delivery or runtime I/O.

One template per ``EventKind``, keyed by the ``EVENT_RULES`` template id. A template is fixed
Arabic text plus a closed list of field lines; a field value is never interpolated as text:

* identity fields pass the ``notify_model`` identity grammar again (through ``sanitize_fields``)
  and ``symbol`` additionally passes the closed symbol pattern;
* numbers are printed as ASCII ``FormattedNumber`` text (signed ones through ``fmt_signed``);
* every value is wrapped in a left-to-right isolate, which is how this plain-text channel
  honours the ``FormattedNumber.isolate`` boundary the portal applies in markup;
* the subject is fixed text only, so no value can reach a mail header.

This module sends nothing and holds no address, key or SMTP setting.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from trader_domain.brain_pack import PACK_SYMBOL_PATTERN
from trader_domain.notify_model import (
    EVENT_RULES,
    MONEY_FIELDS,
    SAFE_FIELDS,
    EventKind,
    Urgency,
    sanitize_fields,
)
from trader_domain.portal_view import FormattedNumber, fmt_signed

LRI: Final = "\u2066"
PDI: Final = "\u2069"
AMOUNTS_HIDDEN_AR: Final = "المبالغ مخفية حسب إعداد التنبيهات."
NO_VALUES_AR: Final = "لا يوجد"
MAX_NUMBER_TEXT: Final = 48
_MAX_UTC_NS: Final = 253_402_300_799 * 1_000_000_000  # 9999-12-31T23:59:59Z
_NS_PER_S: Final = 1_000_000_000
_SYMBOL: Final = re.compile(PACK_SYMBOL_PATTERN)
_TEMPLATE_ID: Final = re.compile(r"notify\.[a-z0-9_]{1,64}\.ar")
_SIGNED_PLACES: Final = MappingProxyType({"gross_pnl": 2, "funding": 2, "net_pnl": 2, "roe_r": 2})
_FORBIDDEN_TEXT: Final = ("\r", "\n", "{", "}", "\u202a", "\u202c", LRI, PDI)


def _arabic(value: object, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be a string")
    if not value or value.strip() != value or not value.isprintable():
        raise ValueError(f"{name} must be non-empty, trimmed and printable")
    if any(mark in value for mark in _FORBIDDEN_TEXT):
        raise ValueError(f"{name} must be fixed single-line text without placeholders")
    if not any("\u0600" <= character <= "\u06ff" for character in value):
        raise ValueError(f"{name} must contain Arabic letters")
    if any(character.isascii() and character.isalpha() for character in value):
        raise ValueError(f"{name} must not contain Latin letters")
    return value


@dataclass(frozen=True, slots=True)
class FieldLine:
    """One fixed Arabic label followed by one allow-listed field value."""

    label: str
    field: str
    required: bool = True

    def __post_init__(self) -> None:
        _arabic(self.label, "label")
        if type(self.field) is not str or self.field not in SAFE_FIELDS:
            raise ValueError("a template field must be a never-secret allow-listed name")
        if type(self.required) is not bool:
            raise TypeError("required must be a native bool")


@dataclass(frozen=True, slots=True)
class NotifyTemplate:
    template_id: str
    subject: str
    headline: str
    lines: tuple[FieldLine, ...]

    def __post_init__(self) -> None:
        if type(self.template_id) is not str or _TEMPLATE_ID.fullmatch(self.template_id) is None:
            raise ValueError("a fixed notification template id is required")
        _arabic(self.subject, "subject")
        _arabic(self.headline, "headline")
        if type(self.lines) is not tuple or any(type(line) is not FieldLine for line in self.lines):
            raise TypeError("lines must be a tuple of FieldLine")
        names = [line.field for line in self.lines]
        if len(set(names)) != len(names):
            raise ValueError("a template names each field once")

    @property
    def fields(self) -> frozenset[str]:
        """Every field name this template may print."""
        return frozenset(line.field for line in self.lines)

    @property
    def money_fields(self) -> frozenset[str]:
        return self.fields & MONEY_FIELDS


@dataclass(frozen=True, slots=True)
class RenderedNotification:
    template_id: str
    subject: str
    body: str


def _req(label: str, field: str) -> FieldLine:
    return FieldLine(label, field, required=True)


def _opt(label: str, field: str) -> FieldLine:
    return FieldLine(label, field, required=False)


_EVENT_ID: Final = _req("رقم الحدث", "event_id")
_TIME: Final = _req("وقت الحدث", "occurred_utc_ns")
_REASON: Final = _req("رمز السبب", "reason_code")
_SYMBOL_LINE: Final = _req("الرمز", "symbol")
_PNL_LINES: Final = (
    _req("الربح أو الخسارة قبل التكاليف", "gross_pnl"),
    _req("العمولات", "commission"),
    _req("التمويل", "funding"),
    _req("الانزلاق", "slippage"),
    _req("صافي الربح أو الخسارة", "net_pnl"),
)
_POSITION_LINES: Final = (
    _opt("سعر العلامة", "mark_price"),
    _opt("سعر وقف الخسارة", "stop_price"),
    _opt("أسعار جني الربح", "take_profit_prices"),
    _opt("الكمية", "quantity"),
    _opt("الهامش الابتدائي", "initial_margin"),
    _opt("القيمة الاسمية", "notional"),
    _opt("المخاطرة عند الدخول", "risk_at_entry"),
)
_RESULT_LINES: Final = (
    _req("صافي الربح أو الخسارة", "net_pnl"),
    _req("العائد بوحدة المخاطرة", "roe_r"),
)
_SUMMARY_LINES: Final = (
    _req("عدد الصفقات", "trade_count"),
    _req("التنبيهات المفتوحة", "alert_count"),
    _req("درجة السلّم", "ladder_step"),
    _req("حالة العقول", "brain_state"),
)

_URGENCY_AR: Final = MappingProxyType(
    {
        Urgency.URGENT: "عاجل",
        Urgency.IMMEDIATE: "تنبيه",
        Urgency.KEY_COUNTDOWN: "مفتاح المنصة",
        Urgency.SUMMARY: "ملخص",
        Urgency.TEST: "اختبار",
    }
)

# event -> (subject without its urgency word, headline, field lines after the event id)
_ROWS: Final[Mapping[EventKind, tuple[str, str, tuple[FieldLine, ...]]]] = MappingProxyType(
    {
        EventKind.HUMAN_STOP: (
            "إيقاف ينتظر قرارك",
            "النظام متوقف وينتظر قرارك أنت؛ لن يستأنف من تلقاء نفسه.",
            (_REASON,),
        ),
        EventKind.BRAINS_DOWN: (
            "كل العقول متوقفة",
            "كل العقول غير متاحة؛ أوقفت الإدخالات الجديدة والحماية تعمل.",
            (_req("حالة العقول", "brain_state"), _req("حالة الحماية", "protection_state")),
        ),
        EventKind.EXCHANGE_KEY_INVALID: (
            "مفتاح المنصة غير صالح",
            "المنصة رفضت مفتاح الحساب؛ راجع المفتاح من البوابة.",
            (_req("الحالة", "status"),),
        ),
        EventKind.RECOVERY_FAILED: (
            "فشل الاستعادة بعد إعادة التشغيل",
            "لم تكتمل الاستعادة بعد إعادة التشغيل؛ التداول متوقف حتى تراجعها.",
            (_req("رقم الانقطاع", "outage_id"), _req("حالة الاستعادة", "recovery_state")),
        ),
        EventKind.UNPROTECTED_POSITION: (
            "صفقة بلا حماية",
            "توجد صفقة مفتوحة بلا أمر وقف خسارة مؤكد على المنصة.",
            (
                _SYMBOL_LINE,
                _req("حالة الحماية", "protection_state"),
                _opt("الكمية", "quantity"),
                _opt("سعر العلامة", "mark_price"),
                _opt("القيمة الاسمية", "notional"),
            ),
        ),
        EventKind.DISK_LOW: (
            "مساحة القرص منخفضة",
            "المساحة الحرة على القرص أقل من الحد الآمن.",
            (_req("المساحة الحرة بالجيبي بايت", "disk_free_gib"),),
        ),
        EventKind.BRAIN_SIGN_IN_REQUIRED: (
            "عقل يحتاج تسجيل دخول",
            "أحد العقول يحتاج تسجيل الدخول من جديد من صفحة العقول في البوابة.",
            (_req("المزوّد", "provider"), _req("حالة العقول", "brain_state")),
        ),
        EventKind.LARGE_LOSS: (
            "خسارة كبيرة",
            "أغلقت صفقة بخسارة تجاوزت حد التنبيه.",
            (_SYMBOL_LINE, *_RESULT_LINES, *_POSITION_LINES),
        ),
        EventKind.LARGE_PROFIT: (
            "ربح كبير",
            "أغلقت صفقة بربح تجاوز حد التنبيه.",
            (_SYMBOL_LINE, *_RESULT_LINES, *_POSITION_LINES),
        ),
        EventKind.EMERGENCY_STOP: (
            "إيقاف طارئ",
            "نُفّذ الإيقاف الطارئ.",
            (_REASON,),
        ),
        EventKind.RISK_ALERT: (
            "تنبيه مخاطر",
            "سجّل محرك المخاطر تنبيهًا.",
            (_REASON, _opt("الرمز", "symbol")),
        ),
        EventKind.EXCHANGE_ERROR: (
            "خطأ من المنصة",
            "أعادت المنصة خطأ يحتاج متابعة.",
            (_REASON, _opt("الرمز", "symbol")),
        ),
        EventKind.PROVIDER_FAILURE: (
            "تعطل مزوّد ذكاء",
            "أحد مزوّدي الذكاء لا يستجيب.",
            (_req("المزوّد", "provider"), _REASON),
        ),
        EventKind.LADDER_STEP: (
            "تغيّر درجة السلّم",
            "تغيّرت درجة سلّم المخاطرة.",
            (_req("درجة السلّم", "ladder_step"), _REASON),
        ),
        EventKind.AUTOMATIC_RESUME: (
            "استئناف تلقائي",
            "استأنف النظام العمل تلقائيًا بعد زوال سبب التوقف.",
            (_REASON,),
        ),
        EventKind.STRATEGY_PROMOTION: (
            "ترقية استراتيجية",
            "تغيّرت مرحلة إحدى الاستراتيجيات.",
            (_req("الاستراتيجية", "strategy_id"), _req("الحالة", "status")),
        ),
        EventKind.RECOVERY_DONE: (
            "اكتملت الاستعادة",
            "اكتملت الاستعادة بعد الانقطاع؛ سجل الانقطاع متاح في البوابة.",
            (
                _req("رقم الانقطاع", "outage_id"),
                _req("حالة الاستعادة", "recovery_state"),
                _req("حالة الحماية", "protection_state"),
            ),
        ),
        EventKind.UPDATE_RESULT: (
            "نتيجة التحديث",
            "انتهت عملية تحديث البرنامج.",
            (_req("الإصدار", "release_version"), _req("النتيجة", "update_result")),
        ),
        EventKind.KEY_COUNTDOWN: (
            "اقتراب انتهاء المفتاح",
            "مفتاح المنصة يقترب من موعد انتهائه المتوقع؛ جدّده قبل الموعد.",
            (_req("الأيام المتبقية", "days_remaining"),),
        ),
        EventKind.TRADE_SUMMARY: (
            "ملخص الصفقات",
            "ملخص الصفقات المفتوحة والمغلقة في هذه الفترة.",
            (
                _req("عدد الصفقات", "trade_count"),
                *(_opt(line.label, line.field) for line in _PNL_LINES),
            ),
        ),
        EventKind.DAILY_SUMMARY: (
            "الملخص اليومي",
            "ملخص اليوم الماضي.",
            (*_SUMMARY_LINES, *_PNL_LINES),
        ),
        EventKind.WEEKLY_SUMMARY: (
            "الملخص الأسبوعي",
            "ملخص الأسبوع الماضي.",
            (*_SUMMARY_LINES, *_PNL_LINES),
        ),
        EventKind.TEST: (
            "رسالة اختبار",
            "هذه رسالة اختبار للتأكد من وصول التنبيهات.",
            (),
        ),
    }
)


def _build() -> Mapping[str, NotifyTemplate]:
    table: dict[str, NotifyTemplate] = {}
    for event, (subject, headline, lines) in _ROWS.items():
        rule = EVENT_RULES[event]
        table[rule.template_id] = NotifyTemplate(
            template_id=rule.template_id,
            subject=f"{_URGENCY_AR[rule.urgency]}: {subject}",
            headline=headline,
            lines=(_EVENT_ID, *lines, _TIME),
        )
    return MappingProxyType(table)


TEMPLATES: Final = _build()


def template_for(event: EventKind) -> NotifyTemplate:
    if type(event) is not EventKind:
        raise TypeError("a native notification EventKind is required")
    return TEMPLATES[EVENT_RULES[event].template_id]


def _isolated(number: FormattedNumber, *, bounded: bool = True) -> str:
    if type(number) is not FormattedNumber or number.isolate is not True:
        raise TypeError("an isolated FormattedNumber is required")
    if bounded and len(number.text) > MAX_NUMBER_TEXT:
        raise ValueError("a notification number is too long to print")
    return f"{LRI}{number.text}{PDI}"


def _plain(value: Decimal) -> FormattedNumber:
    return FormattedNumber(text=format(abs(value) if value.is_zero() else value, "f"))


def _utc_text(value: int) -> FormattedNumber:
    if value > _MAX_UTC_NS:
        raise ValueError("occurred_utc_ns is outside the printable UTC range")
    moment = datetime.fromtimestamp(value // _NS_PER_S, tz=UTC)
    return FormattedNumber(text=moment.strftime("%Y-%m-%d %H:%M:%S") + " UTC")


def _value_text(name: str, value: object) -> str:
    """Print one value ``sanitize_fields`` already validated; every branch re-checks its type."""
    if type(value) is str:
        if name == "symbol" and _SYMBOL.fullmatch(value) is None:
            raise ValueError("symbol must match the closed symbol pattern")
        return _isolated(FormattedNumber(text=value), bounded=False)
    if type(value) is int:
        return _isolated(_utc_text(value) if name == "occurred_utc_ns" else _plain(Decimal(value)))
    if type(value) is tuple:
        if not value:
            return NO_VALUES_AR
        return " ".join(_isolated(_plain(price)) for price in value)
    if type(value) is not Decimal:
        raise TypeError(f"{name} has no printable notification type")
    if name in _SIGNED_PLACES:
        return _isolated(fmt_signed(value, _SIGNED_PLACES[name]))
    return _isolated(_plain(value))


def _checked_fields(
    template: NotifyTemplate, fields: Mapping[str, object], *, include_amounts: bool
) -> Mapping[str, object]:
    if type(fields) is not MappingProxyType:
        raise TypeError("only the read-only mapping returned by sanitize_fields is accepted")
    safe = sanitize_fields(fields, include_amounts=include_amounts)
    if set(safe) != set(fields):
        raise ValueError("a money field is present while amounts are off")
    extra = set(safe) - template.fields
    if extra:
        raise ValueError("a field outside this template is refused")
    for line in template.lines:
        hidden = line.field in MONEY_FIELDS and not include_amounts
        if line.required and not hidden and line.field not in safe:
            raise ValueError(f"{line.field} is required by this template")
    return safe


def render(
    event: EventKind, fields: Mapping[str, object], *, include_amounts: bool
) -> RenderedNotification:
    """Fixed Arabic subject and body for ``event`` from sanitized fields only."""
    template = template_for(event)
    safe = _checked_fields(template, fields, include_amounts=include_amounts)
    body = [template.headline]
    body.extend(
        f"{line.label}: {_value_text(line.field, safe[line.field])}"
        for line in template.lines
        if line.field in safe
    )
    if template.money_fields and not include_amounts:
        body.append(AMOUNTS_HIDDEN_AR)
    return RenderedNotification(
        template_id=template.template_id, subject=template.subject, body="\n".join(body)
    )
