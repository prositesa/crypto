"""Pure FN12 notification rules preserve safety and never perform delivery."""

from decimal import Decimal
from typing import cast

import pytest

from trader_domain.notify_model import (
    EVENT_RULES,
    KEY_COUNTDOWN_DAYS,
    MONEY_FIELDS,
    EventKind,
    EventRule,
    Urgency,
    coalesce,
    delivery_key,
    key_countdown_due,
    repeat_due,
    rule_for,
    sanitize_fields,
)


def test_every_event_has_one_fixed_template_and_the_plan_urgency() -> None:
    assert len(EventKind) == 23
    assert set(EVENT_RULES) == set(EventKind)
    assert len({rule.template_id for rule in EVENT_RULES.values()}) == len(EventKind)
    for event in EventKind:
        rule = rule_for(event)
        assert rule.template_id == f"notify.{event.value.lower()}.ar"
        if event in {
            EventKind.HUMAN_STOP,
            EventKind.BRAINS_DOWN,
            EventKind.EXCHANGE_KEY_INVALID,
            EventKind.RECOVERY_FAILED,
            EventKind.UNPROTECTED_POSITION,
            EventKind.DISK_LOW,
        }:
            assert rule.urgency is Urgency.URGENT
        elif event is EventKind.KEY_COUNTDOWN:
            assert rule.urgency is Urgency.KEY_COUNTDOWN
        elif event in {EventKind.TRADE_SUMMARY, EventKind.DAILY_SUMMARY, EventKind.WEEKLY_SUMMARY}:
            assert rule.urgency is Urgency.SUMMARY
        elif event is EventKind.TEST:
            assert rule.urgency is Urgency.TEST
        else:
            assert rule.urgency is Urgency.IMMEDIATE


def test_event_rule_rejects_non_native_or_free_text_values() -> None:
    with pytest.raises(TypeError):
        EventRule("URGENT", "notify.test.ar")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="fixed notification template"):
        EventRule(Urgency.TEST, "untrusted free text")
    with pytest.raises(TypeError):
        rule_for("TEST")  # type: ignore[arg-type]


def test_only_active_urgent_conditions_repeat_at_the_exact_boundary() -> None:
    assert not repeat_due(
        EventKind.DISK_LOW, condition_active=True, elapsed_ns=59, repeat_interval_ns=60
    )
    assert repeat_due(
        EventKind.DISK_LOW, condition_active=True, elapsed_ns=60, repeat_interval_ns=60
    )
    assert repeat_due(
        EventKind.DISK_LOW, condition_active=True, elapsed_ns=61, repeat_interval_ns=60
    )
    assert not repeat_due(
        EventKind.DISK_LOW, condition_active=False, elapsed_ns=600, repeat_interval_ns=60
    )
    urgent = {
        EventKind.HUMAN_STOP,
        EventKind.BRAINS_DOWN,
        EventKind.EXCHANGE_KEY_INVALID,
        EventKind.RECOVERY_FAILED,
        EventKind.UNPROTECTED_POSITION,
        EventKind.DISK_LOW,
    }
    for event in set(EventKind) - urgent:
        assert not repeat_due(event, condition_active=True, elapsed_ns=600, repeat_interval_ns=60)


def test_repeat_inputs_are_strictly_validated() -> None:
    with pytest.raises(TypeError):
        repeat_due(
            EventKind.DISK_LOW,
            condition_active=1,  # type: ignore[arg-type]
            elapsed_ns=60,
            repeat_interval_ns=60,
        )
    with pytest.raises(ValueError, match="non-negative integer"):
        repeat_due(EventKind.DISK_LOW, condition_active=True, elapsed_ns=-1, repeat_interval_ns=60)
    with pytest.raises(ValueError, match="above zero"):
        repeat_due(EventKind.DISK_LOW, condition_active=True, elapsed_ns=60, repeat_interval_ns=0)


def test_only_trade_summaries_coalesce_inside_the_window() -> None:
    assert coalesce(EventKind.TRADE_SUMMARY, previous_utc_ns=100, occurred_utc_ns=159, window_ns=60)
    assert not coalesce(
        EventKind.TRADE_SUMMARY, previous_utc_ns=100, occurred_utc_ns=160, window_ns=60
    )
    assert not coalesce(
        EventKind.TRADE_SUMMARY, previous_utc_ns=None, occurred_utc_ns=160, window_ns=60
    )
    assert not coalesce(
        EventKind.DAILY_SUMMARY, previous_utc_ns=100, occurred_utc_ns=159, window_ns=60
    )
    with pytest.raises(ValueError, match="cannot precede"):
        coalesce(EventKind.TRADE_SUMMARY, previous_utc_ns=160, occurred_utc_ns=159, window_ns=60)
    with pytest.raises(ValueError, match="above zero"):
        coalesce(EventKind.TRADE_SUMMARY, previous_utc_ns=100, occurred_utc_ns=159, window_ns=0)


def test_delivery_keys_are_bounded_and_separate_thresholds_and_windows() -> None:
    assert delivery_key(EventKind.KEY_COUNTDOWN, "30") == "KEY_COUNTDOWN:30"
    assert delivery_key(EventKind.KEY_COUNTDOWN, "14") != delivery_key(
        EventKind.KEY_COUNTDOWN, "30"
    )
    assert delivery_key(EventKind.TRADE_SUMMARY, "1000") != delivery_key(
        EventKind.TRADE_SUMMARY, "2000"
    )
    with pytest.raises(ValueError, match="bounded notification identity"):
        delivery_key(EventKind.TEST, "free text with spaces")


def test_key_countdown_is_limited_to_the_plan_thresholds_and_not_repeated() -> None:
    assert frozenset({30, 14, 7, 3, 1}) == KEY_COUNTDOWN_DAYS
    for day in (30, 14, 7, 3, 1):
        assert key_countdown_due(day, already_sent=False)
        assert not key_countdown_due(day, already_sent=True)
    for day in (0, 2, 6, 15, 29, 90):
        assert not key_countdown_due(day, already_sent=False)


def test_amount_redaction_removes_every_money_field_and_keeps_safe_facts() -> None:
    money = {
        name: (Decimal(1),) if name == "take_profit_prices" else Decimal(1)
        for name in MONEY_FIELDS
    }
    fields = {**money, "symbol": "BTCUSDT", "days_remaining": 30}
    redacted = sanitize_fields(fields, include_amounts=False)
    assert redacted == {"symbol": "BTCUSDT", "days_remaining": 30}
    assert not set(redacted) & MONEY_FIELDS
    included = sanitize_fields(fields, include_amounts=True)
    assert set(included) == set(fields)
    mutable = cast("dict[str, object]", included)
    with pytest.raises(TypeError):
        mutable["symbol"] = "ETHUSDT"


@pytest.mark.parametrize(
    "name",
    [
        "account_id",
        "key_id",
        "password",
        "secret",
        "api_key",
        "api_secret",
        "sign_in_code",
        "smtp_password",
        "email",
        "body",
        "url",
        "auth_token",
        "credentials",
        "secret_canary",
    ],
)
def test_secret_and_untrusted_fields_are_refused_even_with_amounts_off(name: str) -> None:
    with pytest.raises(ValueError, match="never-secret"):
        sanitize_fields({name: "SYNTHETIC_CANARY"}, include_amounts=False)


@pytest.mark.parametrize(
    "fields",
    [
        {"symbol": "BTC USDT"},
        {"symbol": "BTC\nUSDT"},
        {"days_remaining": True},
        {"days_remaining": -1},
        {"net_pnl": 1},
        {"net_pnl": Decimal("NaN")},
        {"net_pnl": Decimal("Infinity")},
        {"disk_free_gib": Decimal(-1)},
        {"take_profit_prices": [Decimal(1)]},
        {"take_profit_prices": (Decimal("NaN"),)},
    ],
)
def test_field_values_require_their_native_bounded_types(fields: dict[str, object]) -> None:
    with pytest.raises(
        ValueError, match=r"native|bounded|non-negative|must not be negative|tuple of finite"
    ):
        sanitize_fields(fields, include_amounts=True)


def test_field_container_and_redaction_switch_are_validated() -> None:
    with pytest.raises(TypeError):
        sanitize_fields([], include_amounts=True)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        sanitize_fields({}, include_amounts=1)  # type: ignore[arg-type]
