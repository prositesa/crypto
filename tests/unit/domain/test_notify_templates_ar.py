"""The FN12 Arabic template table is complete, fixed and never prints an unsanitized value."""

import re
from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType

import pytest

from trader_domain import notify_templates_ar as subject
from trader_domain.notify_model import (
    EVENT_RULES,
    MONEY_FIELDS,
    SAFE_FIELDS,
    EventKind,
    sanitize_fields,
)
from trader_domain.notify_templates_ar import (
    AMOUNTS_HIDDEN_AR,
    LRI,
    NO_VALUES_AR,
    PDI,
    TEMPLATES,
    FieldLine,
    NotifyTemplate,
    RenderedNotification,
    render,
    template_for,
)

CANARY = "sk-CANARY-9f3a7c1e5b2d4f60"
_ISOLATE = re.compile(f"{LRI}[^{LRI}{PDI}]*{PDI}")
_SAMPLES: Mapping[str, object] = MappingProxyType(
    {
        "event_id": "evt_7001",
        "outage_id": "out_42",
        "strategy_id": "strat.alpha-1",
        "release_version": "1.4.2",
        "ladder_step": "L2",
        "provider": "claude",
        "status": "REJECTED",
        "reason_code": "DECAY_OFF",
        "brain_state": "ALL_DOWN",
        "recovery_state": "FAILED",
        "protection_state": "UNPROTECTED",
        "update_result": "ROLLED_BACK",
        "symbol": "BTCUSDT",
        "occurred_utc_ns": 1_794_466_800_000_000_000,
        "trade_count": 5,
        "alert_count": 3,
        "disk_free_gib": Decimal("9.5"),
        "gross_pnl": Decimal("-812.34"),
        "commission": Decimal("11.27"),
        "funding": Decimal("-3.91"),
        "slippage": Decimal("6.13"),
        "net_pnl": Decimal("-833.65"),
        "roe_r": Decimal("-1.37"),
        "mark_price": Decimal("64321.75"),
        "stop_price": Decimal("63888.25"),
        "take_profit_prices": (Decimal("65111.5"), Decimal("65999.125")),
        "quantity": Decimal("0.137"),
        "initial_margin": Decimal("441.86"),
        "notional": Decimal("8812.07975"),
        "risk_at_entry": Decimal("59.38"),
    }
)


def _full(event: EventKind, *, include_amounts: bool) -> Mapping[str, object]:
    """Every field of the template, through the real sanitizer."""
    names = template_for(event).fields
    return sanitize_fields(
        {name: _SAMPLES[name] for name in sorted(names)}, include_amounts=include_amounts
    )


def _census_problems(table: Mapping[str, NotifyTemplate]) -> list[str]:
    problems: list[str] = []
    expected = {rule.template_id for rule in EVENT_RULES.values()}
    if set(table) != expected:
        problems.append(f"ids differ: {sorted(set(table) ^ expected)}")
    if len(table) != len(EventKind):
        problems.append("row count differs from EventKind")
    for template_id, template in table.items():
        if template.template_id != template_id:
            problems.append(f"{template_id}: key and row id differ")
        if not template.fields <= SAFE_FIELDS:
            problems.append(f"{template_id}: field outside SAFE_FIELDS")
    return problems


def _money_values(fields: Mapping[str, object]) -> list[str]:
    values: list[str] = []
    for name in sorted(MONEY_FIELDS & set(fields)):
        value = fields[name]
        for item in value if isinstance(value, tuple) else (value,):
            assert isinstance(item, Decimal)
            values.append(format(abs(item), "f"))
    return values


def _amounts_off_leaks(event: EventKind) -> list[str]:
    """Money values and labels the subject prints when handed money with amounts off.

    The control feeds ``render`` the amounts-ON sanitized mapping (every money value present)
    together with ``include_amounts=False``. A correct subject refuses it or prints none of the
    money values and labels; whatever it prints is returned as a leak.
    """
    template = template_for(event)
    money_on = _full(event, include_amounts=True)
    try:
        shown = render(event, money_on, include_amounts=False)
    except ValueError:
        return []
    text = shown.subject + "\n" + shown.body
    labels = [line.label for line in template.lines if line.field in MONEY_FIELDS]
    printed = [value for value in _money_values(money_on) if value in text]
    printed.extend(f"label:{label}" for label in labels if f"{label}: " in text)
    return printed


def _outcome(event: object, fields: object, *, include_amounts: bool = True) -> str:
    try:
        shown = render(event, fields, include_amounts=include_amounts)  # type: ignore[arg-type]
    except (TypeError, ValueError) as error:
        return f"refused:{type(error).__name__}"
    return "accepted:" + shown.body


def test_the_table_is_exactly_one_template_per_event_and_rule_id() -> None:
    assert _census_problems(TEMPLATES) == []
    assert len(TEMPLATES) == len(EventKind) == 22
    assert {template_for(event).template_id for event in EventKind} == set(TEMPLATES)
    for event in EventKind:
        assert template_for(event) is TEMPLATES[f"notify.{event.value.lower()}.ar"]
    with pytest.raises(TypeError):
        template_for("TEST")  # type: ignore[arg-type]


def test_mutant_missing_template_row_turns_the_census_red() -> None:
    for event in EventKind:
        mutant = dict(TEMPLATES)
        del mutant[EVENT_RULES[event].template_id]
        assert _census_problems(mutant) != []
    renamed = dict(TEMPLATES)
    renamed["notify.extra.ar"] = renamed.pop("notify.test.ar")
    assert _census_problems(renamed) != []


def test_key_health_has_no_expiry_countdown_and_recovery_does_not_wait_for_a_human() -> None:
    key = render(
        EventKind.EXCHANGE_KEY_INVALID,
        _full(EventKind.EXCHANGE_KEY_INVALID, include_amounts=True),
        include_amounts=True,
    )
    assert "رفضت مفتاح" in key.body
    for template in TEMPLATES.values():
        assert "days_remaining" not in template.fields
        assert "انتهاء المفتاح" not in template.subject
        assert "موعد انتهائه" not in template.headline
    recovery = render(
        EventKind.RECOVERY_FAILED,
        _full(EventKind.RECOVERY_FAILED, include_amounts=True),
        include_amounts=True,
    )
    assert "الاستعادة والفحص التلقائي" in recovery.body
    assert "حتى تراجعها" not in recovery.body


def test_every_placeholder_is_a_safe_field_and_every_safe_field_is_used() -> None:
    used: set[str] = set()
    for template in TEMPLATES.values():
        assert template.fields <= SAFE_FIELDS
        assert template.money_fields == template.fields & MONEY_FIELDS
        assert template.lines[0].field == "event_id"
        assert template.lines[-1].field == "occurred_utc_ns"
        used |= template.fields
    assert used == SAFE_FIELDS
    with pytest.raises(ValueError, match="never-secret"):
        FieldLine("كلمة السر", "smtp_password")
    with pytest.raises(ValueError, match="never-secret"):
        FieldLine("رقم الحساب", "account_id")


def test_fixed_text_is_arabic_single_line_and_carries_no_placeholder() -> None:
    for template in TEMPLATES.values():
        texts = [template.subject, template.headline, *(line.label for line in template.lines)]
        for text in texts:
            assert any("\u0600" <= character <= "\u06ff" for character in text)
            assert not any(character.isascii() and character.isalpha() for character in text)
            assert not any(mark in text for mark in ("{", "}", "\n", "\r", "%", LRI, PDI))
    for bad in ("Disk low", "قرص {disk_free_gib}", "سطر\nسطر", "قرص disk", " قرص", ""):
        with pytest.raises(ValueError, match="must "):
            FieldLine(bad, "event_id")
        with pytest.raises(ValueError, match="must "):
            NotifyTemplate("notify.test.ar", bad, "عنوان", ())
    with pytest.raises(ValueError, match="template id"):
        NotifyTemplate("free text", "اختبار", "عنوان", ())
    with pytest.raises(ValueError, match="once"):
        NotifyTemplate(
            "notify.test.ar",
            "اختبار",
            "عنوان",
            (FieldLine("رقم", "event_id"), FieldLine("رقم آخر", "event_id")),
        )


@pytest.mark.parametrize("event", list(EventKind))
def test_rendered_message_is_arabic_with_every_value_isolated(event: EventKind) -> None:
    template = template_for(event)
    shown = render(event, _full(event, include_amounts=True), include_amounts=True)
    assert type(shown) is RenderedNotification
    assert shown.template_id == EVENT_RULES[event].template_id
    assert shown.subject == template.subject
    assert "\n" not in shown.subject
    assert LRI not in shown.subject
    lines = shown.body.split("\n")
    assert lines[0] == template.headline
    assert len(lines) == 1 + len(template.lines)
    for line, row in zip(lines[1:], template.lines, strict=True):
        label, _, value = line.partition(": ")
        assert label == row.label
        if row.field == "take_profit_prices":
            assert _ISOLATE.sub("", value).strip() == ""
        else:
            assert _ISOLATE.fullmatch(value) is not None
    outside = _ISOLATE.sub("", shown.body)
    assert not any(character.isascii() and character.isalnum() for character in outside)
    assert "{" not in shown.body
    assert "}" not in shown.body
    assert any("\u0600" <= character <= "\u06ff" for character in shown.body)


def test_values_print_exactly_through_the_fixed_number_grammar() -> None:
    shown = render(
        EventKind.LARGE_LOSS,
        _full(EventKind.LARGE_LOSS, include_amounts=True),
        include_amounts=True,
    )
    assert shown.subject == "تنبيه: خسارة كبيرة"
    assert shown.body.split("\n") == [
        "أغلقت صفقة بخسارة تجاوزت حد التنبيه.",
        f"رقم الحدث: {LRI}evt_7001{PDI}",
        f"الرمز: {LRI}BTCUSDT{PDI}",
        f"صافي الربح أو الخسارة: {LRI}-833.65{PDI}",
        f"العائد بوحدة المخاطرة: {LRI}-1.37{PDI}",
        f"سعر العلامة: {LRI}64321.75{PDI}",
        f"سعر وقف الخسارة: {LRI}63888.25{PDI}",
        f"أسعار جني الربح: {LRI}65111.5{PDI} {LRI}65999.125{PDI}",
        f"الكمية: {LRI}0.137{PDI}",
        f"الهامش الابتدائي: {LRI}441.86{PDI}",
        f"القيمة الاسمية: {LRI}8812.07975{PDI}",
        f"المخاطرة عند الدخول: {LRI}59.38{PDI}",
        f"وقت الحدث: {LRI}2026-11-12 07:00:00 UTC{PDI}",
    ]
    profit = sanitize_fields(
        {
            "event_id": "evt_1",
            "symbol": "ETHUSDT",
            "net_pnl": Decimal("12.345"),
            "roe_r": Decimal("-0.001"),
            "take_profit_prices": (),
            "quantity": Decimal("-0E-8"),
            "occurred_utc_ns": 0,
        },
        include_amounts=True,
    )
    body = render(EventKind.LARGE_PROFIT, profit, include_amounts=True).body.split("\n")
    assert f"صافي الربح أو الخسارة: {LRI}+12.34{PDI}" in body
    assert f"العائد بوحدة المخاطرة: {LRI}0.00{PDI}" in body
    assert f"أسعار جني الربح: {NO_VALUES_AR}" in body
    assert f"الكمية: {LRI}0.00000000{PDI}" in body
    assert f"وقت الحدث: {LRI}1970-01-01 00:00:00 UTC{PDI}" in body
    disk = sanitize_fields(
        {"event_id": "evt_2", "disk_free_gib": Decimal("9.5"), "occurred_utc_ns": 1},
        include_amounts=False,
    )
    shown = render(EventKind.DISK_LOW, disk, include_amounts=False)
    assert shown.subject == "عاجل: مساحة القرص منخفضة"
    assert f"المساحة الحرة بالجيبي بايت: {LRI}9.5{PDI}" in shown.body.split("\n")
    assert AMOUNTS_HIDDEN_AR not in shown.body


@pytest.mark.parametrize("event", list(EventKind))
def test_amounts_off_removes_every_money_value_and_label(event: EventKind) -> None:
    template = template_for(event)
    assert _amounts_off_leaks(event) == []
    shown = render(event, _full(event, include_amounts=False), include_amounts=False)
    lines = shown.body.split("\n")
    money_labels = {line.label for line in template.lines if line.field in MONEY_FIELDS}
    assert not any(line.partition(": ")[0] in money_labels for line in lines)
    assert (lines[-1] == AMOUNTS_HIDDEN_AR) is bool(template.money_fields)
    if template.money_fields:
        on = render(event, _full(event, include_amounts=True), include_amounts=True)
        assert all(value in on.body for value in _money_values(_full(event, include_amounts=True)))
        assert AMOUNTS_HIDDEN_AR not in on.body
        assert _outcome(event, _full(event, include_amounts=True), include_amounts=False) == (
            "refused:ValueError"
        )


def test_mutant_money_leaking_with_amounts_off_turns_the_leak_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def leaky(fields: Mapping[str, object], *, include_amounts: bool) -> Mapping[str, object]:
        del include_amounts
        return sanitize_fields(fields, include_amounts=True)

    money_events = [event for event in EventKind if template_for(event).money_fields]
    assert EventKind.DAILY_SUMMARY in money_events
    assert all(_amounts_off_leaks(event) == [] for event in money_events)
    monkeypatch.setattr(subject, "sanitize_fields", leaky)
    for event in money_events:
        leaks = _amounts_off_leaks(event)
        assert leaks != [], event
        assert any(leak.startswith("label:") for leak in leaks), event


def test_unknown_extra_and_missing_fields_are_refused() -> None:
    event = EventKind.DISK_LOW
    good = {"event_id": "evt_2", "disk_free_gib": Decimal("9.5"), "occurred_utc_ns": 1}
    safe = sanitize_fields(good, include_amounts=True)
    assert _outcome(event, safe).startswith("accepted:")
    extra = sanitize_fields({**good, "symbol": "BTCUSDT"}, include_amounts=True)
    assert _outcome(event, extra) == "refused:ValueError"
    for name in good:
        missing = sanitize_fields(
            {key: value for key, value in good.items() if key != name}, include_amounts=True
        )
        assert _outcome(event, missing) == "refused:ValueError"
    unknown = MappingProxyType({**good, "smtp_password": CANARY})
    assert _outcome(event, unknown) == "refused:ValueError"
    loss = _full(EventKind.LARGE_LOSS, include_amounts=True)
    no_result = MappingProxyType({key: value for key, value in loss.items() if key != "net_pnl"})
    assert _outcome(EventKind.LARGE_LOSS, no_result) == "refused:ValueError"
    optional = MappingProxyType({key: value for key, value in loss.items() if key != "stop_price"})
    assert _outcome(EventKind.LARGE_LOSS, optional).startswith("accepted:")
    assert _outcome("DISK_LOW", safe) == "refused:TypeError"
    with pytest.raises(TypeError):
        render(event, safe, include_amounts=1)  # type: ignore[arg-type]


def test_only_sanitized_values_are_accepted_and_a_canary_never_appears() -> None:
    event = EventKind.EXCHANGE_ERROR
    good = {"event_id": "evt_3", "reason_code": "HTTP_418", "occurred_utc_ns": 5}
    assert _outcome(event, dict(good)) == "refused:TypeError"
    hostile: list[Mapping[str, object]] = [
        {**good, "reason_code": f"free text {CANARY}"},
        {**good, "reason_code": "{event_id}"},
        {**good, "reason_code": "a\nSubject: x"},
        {**good, "reason_code": f"{LRI}x{PDI}"},
        {**good, "event_id": 7},
        {**good, "occurred_utc_ns": "5"},
        {**good, "occurred_utc_ns": True},
        {**good, "occurred_utc_ns": 253_402_300_800 * 1_000_000_000},
        {**good, "symbol": "btc/usdt"},
        {**good, "symbol": "BTC-USDT"},
        {**good, "api_key": CANARY},
        {**good, "note": CANARY},
    ]
    for fields in hostile:
        outcome = _outcome(event, MappingProxyType(fields))
        assert outcome.startswith("refused:"), fields
        assert CANARY not in outcome
    money = MappingProxyType(
        {
            "event_id": "evt_4",
            "symbol": "BTCUSDT",
            "net_pnl": Decimal("NaN"),
            "roe_r": Decimal(1),
            "occurred_utc_ns": 5,
        }
    )
    assert _outcome(EventKind.LARGE_PROFIT, money) == "refused:ValueError"
    huge = MappingProxyType({**money, "net_pnl": Decimal(1), "notional": Decimal("1E+60")})
    assert _outcome(EventKind.LARGE_PROFIT, huge) == "refused:ValueError"
    for fields in hostile[-2:]:
        for candidate in EventKind:
            assert CANARY not in _outcome(candidate, MappingProxyType(fields))


def test_mutant_unsanitized_field_accepted_turns_the_canary_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event = EventKind.EXCHANGE_ERROR
    hostile = MappingProxyType(
        {"event_id": "evt_3", "reason_code": f"free text {CANARY}", "occurred_utc_ns": 5}
    )
    assert _outcome(event, hostile) == "refused:ValueError"

    def trusting(
        template: NotifyTemplate, fields: Mapping[str, object], *, include_amounts: bool
    ) -> Mapping[str, object]:
        del template, include_amounts
        return fields

    monkeypatch.setattr(subject, "_checked_fields", trusting)
    outcome = _outcome(event, hostile)
    assert outcome.startswith("accepted:")
    assert CANARY in outcome
