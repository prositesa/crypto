"""The killing checks the review proposes for each surviving mutant (run INSIDE the runner).

/opt/venv/bin/python -I /src/_wf/mutation/check_survivors.py NAME

Each check is a few lines a test of the tree could hold. Exit 0 on the unmutated tree, 1 when
the check fails (the mutant is caught). Imports the test helpers of /work (the gate's snapshot of
the copied tree); never reads .cache and sends nothing.
"""

import sys
from decimal import Decimal
from fractions import Fraction

sys.path.insert(0, "/work")

from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue  # noqa: E402
from trader_domain.venues import InstrumentKey, VenueId  # noqa: E402

BYBIT, OKX, USD_M, COIN_M = (
    ContractVenue.BYBIT_LINEAR,
    ContractVenue.OKX_SWAP,
    ContractVenue.USD_M,
    ContractVenue.COIN_M,
)
OTHER_TRADE = "trd_01JB0000000000000000000000"


def b05() -> None:
    """OKX notional of three 40-digit numbers is exact (the _TRIPLE_ARITHMETIC bound)."""
    qty = Decimal("1.234567890123456789012345678901234567891")
    value = Decimal("9.876543210987654321098765432109876543211")
    price = Decimal("8.765432109876543210987654321098765432113")
    record = ContractRecord(
        symbol="BTC-USDT-SWAP", pair="BTC-USDT-SWAP", venue=OKX, contract_type_raw="PERPETUAL",
        status_raw="TRADING", underlying_raw="COIN", base_asset="BTC", quote_asset="USDT",
        margin_asset="USDT", tick_size=Decimal("0.1"), step_size=Decimal("0.01"),
        min_price=Decimal(0), max_price=Decimal(0), contract_value=value,
    )
    got = Fraction(record.notional(price, qty))
    want = Fraction(qty) * Fraction(value) * Fraction(price)
    assert got == want, (record.notional(price, qty), want)


def _add_on_usd_m():  # type: ignore[no-untyped-def]
    from tests.unit.risk.support import TRADE_ID, make_intent

    return make_intent(action="ADD", venue="USD_M", trade_ref=TRADE_ID, leg=1)


def e09() -> None:
    """Another trade's reservation on Bybit does not bind THIS trade (held on USD-M)."""
    from tests.unit.risk.input_support import (
        make_account,
        make_inputs,
        make_position,
        make_reservation,
    )
    from trader_domain.risk_inputs import venue_binding_code

    inputs = make_inputs(
        accounts=(make_account(positions=(make_position(),)),),
        reservations=(make_reservation(venue=BYBIT, trade_ref=OTHER_TRADE),),
    )
    assert inputs.trade_segments(_add_on_usd_m().trade_ref) == {USD_M}
    assert venue_binding_code(_add_on_usd_m(), inputs) is None


def e10() -> None:
    """Another trade's COIN-M position does not bind THIS trade (held on USD-M)."""
    from tests.unit.risk.input_support import make_account, make_inputs, make_pool, make_position
    from trader_domain.risk_inputs import venue_binding_code

    other = make_position(venue=COIN_M, symbol="BTCUSD_PERP", trade_ref=OTHER_TRADE,
                          margin_asset="BTC")
    account = make_account(
        pools=(make_pool(), make_pool(venue=COIN_M, asset="BTC")),
        positions=(make_position(), other),
    )
    inputs = make_inputs(accounts=(account,))
    assert inputs.trade_segments(_add_on_usd_m().trade_ref) == {USD_M}
    assert venue_binding_code(_add_on_usd_m(), inputs) is None


def e15() -> None:
    """A clean reconciliation at the very moment of minting is allowed (never AFTER it)."""
    from tests.unit.risk.input_support import NOW_UTC_NS, make_vau

    vau = make_vau(recon_clean_utc_ns=NOW_UTC_NS, issued_utc_ns=NOW_UTC_NS)
    assert vau.recon_clean_utc_ns == vau.issued_utc_ns


def e22() -> None:
    """A Bybit trade outcome is keyed by its own segment (the per-venue loss trips of MV14)."""
    from tests.unit.risk.input_support import make_outcome

    assert make_outcome(venue=BYBIT).key == InstrumentKey(BYBIT, "BTCUSDT")


def g01() -> None:
    """An approval of a Bybit entry is sent to the Bybit account."""
    from tests.unit.risk.support import make_approval

    assert make_approval(venue=BYBIT).venue_id is VenueId.BYBIT
    assert make_approval(venue=OKX, symbol="BTC-USDT-SWAP").venue_id is VenueId.OKX


def g02() -> None:
    """An approval of a Bybit entry names the Bybit instrument."""
    from tests.unit.risk.support import make_approval

    assert make_approval(venue=BYBIT).key == InstrumentKey(BYBIT, "BTCUSDT")


def g05() -> None:
    """The cum continuity report of a Bybit table names the Bybit segment."""
    from trader_domain.risk_inputs import synthetic_paper_table
    from trader_domain.risk_money import cum_continuity_report

    table = synthetic_paper_table(InstrumentKey(BYBIT, "BTCUSDT"), ContractFamily.CRYPTO_PERPETUAL)
    assert table is not None
    assert cum_continuity_report(table).venue is BYBIT


def c14() -> None:
    """`exchange status --symbols` accepts a CJK Extension A ideograph (plan ADDENDUM range)."""
    from trader.admin.ctl.exchange import parse_status_arguments

    parsed = parse_status_arguments(["--symbols", "㐀䶿USDT"])
    assert parsed.options.symbols == ("㐀䶿USDT",), parsed


def c01() -> None:
    """parse_listing refuses a Bybit segment before it reads the body (an empty listing too)."""
    from trader.adapters.binance.parse_market_rest import parse_listing

    try:
        parse_listing(BYBIT, {"symbols": []}, 1)
    except ValueError as exc:
        assert "not to Binance" in str(exc), exc
        return
    except Exception as exc:  # noqa: BLE001 - the mutant raises the parser's own failure
        raise AssertionError(f"not refused by the guard: {exc!r}") from None
    raise AssertionError("an empty Bybit listing was parsed")


def c12() -> None:
    """parse_instrument_risk refuses a Bybit segment before it reads the body."""
    from trader.adapters.binance.parse_instrument_risk import parse_instrument_risk

    try:
        parse_instrument_risk(BYBIT, {"symbols": []}, 1)
    except ValueError as exc:
        assert "not to Binance" in str(exc), exc
        return
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"not refused by the guard: {exc!r}") from None
    raise AssertionError("an empty Bybit listing was parsed")


CHECKS = {f.__name__: f for f in (b05, e09, e10, e15, e22, g01, g02, g05, c14, c01, c12)}

if __name__ == "__main__":
    try:
        CHECKS[sys.argv[1]]()
    except AssertionError as exc:
        print(f"CHECK {sys.argv[1]} FAILED: {exc!r}")
        sys.exit(1)
    print(f"CHECK {sys.argv[1]} PASSED")
    sys.exit(0)
