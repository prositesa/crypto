"""Transient liquidation planning facts must preserve original receipt codecs."""

import json
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exec_machine import ReadObservation
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import MarginType, VenuePosition, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, VenueId


def _codec_values() -> dict[str, object]:
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
    key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    position = VenuePosition(
        scope=scope,
        key=key,
        family=ContractFamily.CRYPTO_PERPETUAL,
        signed_quantity=Decimal("0.001"),
        qty_unit=QuantityUnit.BASE,
        entry_price=Decimal("82759.90"),
        mark_price=Decimal("82786.24"),
        liquidation_price=None,
        leverage=1,
        margin_type=MarginType.ISOLATED,
        margin_asset="USDT",
        unrealized_pnl=Decimal("0.02634"),
        update_time_ms=123,
    )
    result = VenueResult(ClassifiedOutcome(OutcomeClass.ACCEPTED, "paper:committed_read"), position)
    observation = ReadObservation(scope, key, position.family, "entry-codec-baseline", 456, result)
    return {"position": position, "result": result, "observation": observation}


def test_capture_original_liquidation_codec_bytes(capfd: pytest.CaptureFixture[str]) -> None:
    """Capture the pre-change typed/Python and raw JSON transports on real Linux."""
    captured: dict[str, dict[str, str]] = {}
    for name, value in _codec_values().items():
        adapter = TypeAdapter(type(value))
        raw = adapter.dump_json(value)
        json_mode = adapter.dump_python(value, mode="json")
        assert json_mode == json.loads(raw)
        captured[name] = {
            "dump_python_repr": repr(adapter.dump_python(value, mode="python")),
            "dump_json": raw.decode("utf-8"),
            "json_mode_canonical": canonical_bytes(json_mode).decode("ascii"),
        }
    with capfd.disabled():
        print(  # noqa: T201 -- Root-approved one-time Linux byte capture, retained in the official receipt.
            "LIQUIDATION-CODEC-BASELINE " + json.dumps(captured, sort_keys=True), flush=True
        )
