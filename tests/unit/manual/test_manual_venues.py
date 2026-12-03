"""Four actual native venue contracts, with the current futures scope preserved."""

from decimal import Decimal

from tests.unit.manual.test_manual_order import _context, _form
from tests.unit.risk.input_support import make_bybit_spec, make_okx_spec, make_spec
from tests.unit.risk.support import make_limits
from trader_domain.contract_family import ContractVenue
from trader_domain.manual_order import (
    FormRefusal,
    ManualFormCode,
    ManualOrderForm,
    MappedManualOrder,
    map_form_to_intent,
)


def test_supported_native_linear_venues_map_without_symbol_or_currency_translation() -> None:
    for rules in (make_spec(), make_bybit_spec(), make_okx_spec()):
        # Tick-aligned fixture prices; the original spec owns OKX contract units.
        form = ManualOrderForm.model_validate(_form(venue=rules.venue.value, symbol=rules.symbol))
        result = map_form_to_intent(form, rules, make_limits(), context=_context())
        assert isinstance(result, MappedManualOrder)
        assert result.intent.symbol == rules.symbol
        assert result.intent.venue is rules.venue


def test_kraken_native_usd_contract_is_explicit_compatibility_debt() -> None:
    rules = make_spec(
        venue=ContractVenue.KRAKEN_PF,
        symbol="PF_XBTUSD",
        quote_asset="USD",
        margin_asset="USD",
        step=Decimal("0.0001"),
        min_qty=Decimal("0.0001"),
        market_step=Decimal("0.0001"),
        market_min_qty=Decimal("0.0001"),
        min_notional=None,
    )
    form = ManualOrderForm.model_validate(_form(venue="KRAKEN_PF", symbol="PF_XBTUSD"))
    assert map_form_to_intent(form, rules, make_limits(), context=_context()) == FormRefusal(
        ManualFormCode.UNSUPPORTED_PRODUCT
    )
