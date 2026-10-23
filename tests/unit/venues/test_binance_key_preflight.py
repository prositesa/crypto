"""The Binance key verdict equals the preflight's (multi-venue plan task MV2: "Binance wraps the
existing ExchangeKeyModel").

``judge_binance`` (trader_domain.binance_keys) must say what the four key checks and the key-model
statement of the preflight (``trader.sys.preflight.checks``, BX-DC-14) say together: the worst of
them, under every key model. The comparison runs on every PAIR of the nine flags over true, false
and "not said", with the other seven at each of the three, and on a missing restrictions read.
Each check's verdict is the worst stance of its own flags, so a pair-wise agreement with the
exhaustive table of tests/unit/venues/test_venue_keys.py pins every flag's stance. This file
imports the preflight, which imports the Store (Linux only: ``fcntl``).
"""

import itertools
from collections.abc import Iterator
from typing import Final

import pytest

from trader.sys.preflight.checks import (
    check_key_futures_permission,
    check_key_model,
    check_key_other_trading_permissions,
    check_key_trading_scope,
    check_key_transfer_flags,
)
from trader.sys.preflight.facts import ExchangeFacts
from trader_domain.binance_keys import judge_binance
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.venue_keys import KeyVerdict, worst_verdict

FIELDS: Final = (
    "enable_withdrawals",
    "enable_internal_transfer",
    "permits_universal_transfer",
    "enable_spot_and_margin_trading",
    "enable_margin",
    "enable_portfolio_margin_trading",
    "enable_futures",
    "enable_vanilla_options",
    "enable_fix_api_trade",
)
TRI: Final = (True, False, None)


def preflight_verdict(restrictions: ApiRestrictions | None, model: ExchangeKeyModel) -> KeyVerdict:
    facts = ExchangeFacts(
        offset=None,
        account=None,
        balances=None,
        positions=None,
        working_orders=None,
        account_config=None,
        symbol_configs=None,
        restrictions=restrictions,
        margin_scope=(),
    )
    checks = [
        check(facts, model)
        for check in (
            check_key_transfer_flags,
            check_key_trading_scope,
            check_key_futures_permission,
            check_key_other_trading_permissions,
        )
    ]
    ip = None if restrictions is None else restrictions.ip_restrict
    statement = check_key_model(model, ip_restrict=ip)
    results = [*checks, *([statement] if statement is not None else [])]
    return worst_verdict(KeyVerdict(result.status.value) for result in results)


def pairs() -> Iterator[dict[str, bool | None]]:
    """Every pair of flags over TRI x TRI, the other seven at each value of TRI."""
    for first, second in itertools.combinations(FIELDS, 2):
        for base, a, b in itertools.product(TRI, TRI, TRI):
            row: dict[str, bool | None] = dict.fromkeys(FIELDS, base)
            row[first], row[second] = a, b
            yield row


@pytest.mark.parametrize("model", list(ExchangeKeyModel), ids=lambda m: m.value)
def test_the_binance_verdict_is_the_preflights_on_every_pair_of_flags(
    model: ExchangeKeyModel,
) -> None:
    for values in pairs():
        restrictions = ApiRestrictions(**values)  # type: ignore[arg-type]
        assert judge_binance(restrictions, model).verdict is preflight_verdict(
            restrictions, model
        ), values


@pytest.mark.parametrize("model", list(ExchangeKeyModel), ids=lambda m: m.value)
@pytest.mark.parametrize("ip", TRI)
def test_the_ip_restriction_never_changes_either_verdict(
    model: ExchangeKeyModel, ip: bool | None
) -> None:
    clean = dict.fromkeys(FIELDS, False)
    clean["enable_futures"] = model is not ExchangeKeyModel.SEPARATE_READ_TRADE
    restrictions = ApiRestrictions(**clean, ip_restrict=ip)  # type: ignore[arg-type]
    judged = judge_binance(restrictions, model)
    assert judged.verdict is preflight_verdict(restrictions, model)
    assert judged.ip_bound is ip


@pytest.mark.parametrize("model", list(ExchangeKeyModel), ids=lambda m: m.value)
def test_no_binance_answer_is_unknown_in_both(model: ExchangeKeyModel) -> None:
    assert judge_binance(None, model).verdict is KeyVerdict.UNKNOWN
    assert preflight_verdict(None, model) is KeyVerdict.UNKNOWN
