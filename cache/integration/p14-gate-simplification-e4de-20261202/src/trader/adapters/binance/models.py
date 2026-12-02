"""Read results that have no place in ``trader_domain.exchange_models``: small, frozen, Decimal.

Owner document: research/binance.md BX-ACC-01, BX-ACC-02 (position mode, asset mode), BX-ACC-11
(commission rate), BX-DC-18 (unknown enum values are surfaced), BX-FLT-01.
Filled in: Phase 2 (AR-P-02).

``CommissionRate`` is NOT DOCUMENTED field by field in binance.md (it names the endpoint and its
weight only, BX-ACC-11 and section 4.2); its keys are the ones Binance's public API reference uses
and are parsed defensively (``parse_config``). The other types describe how a read went (what was
skipped, which enumeration values this code did not know), not what the exchange holds.
"""

from dataclasses import dataclass

from pydantic import StrictBool

from trader_domain.exchange_models import Amount, ExchangeModel, Symbol


class CommissionRate(ExchangeModel):
    """Maker and taker commission rates of one symbol (fractions of notional, may be negative)."""

    symbol: Symbol
    maker_commission_rate: Amount
    taker_commission_rate: Amount


class PositionMode(ExchangeModel):
    """``GET /fapi/v1/positionSide/dual`` (BX-ACC-01): ``True`` is hedge mode, ``False`` one-way."""

    dual_side_position: StrictBool

    @property
    def is_one_way(self) -> bool:
        """One-way position mode (INV-14)."""
        return not self.dual_side_position


class MultiAssetsMode(ExchangeModel):
    """``GET /fapi/v1/multiAssetsMargin`` (BX-ACC-02): ``True`` is Multi-Assets mode."""

    multi_assets_margin: StrictBool

    @property
    def is_single_asset(self) -> bool:
        """Single-asset margin mode (BX-ACC-02)."""
        return not self.multi_assets_margin


@dataclass(frozen=True, slots=True)
class UnknownEnumValue:
    """An enumeration value this code does not know (BX-DC-18). The model maps it to UNKNOWN."""

    field: str
    value: str


@dataclass(frozen=True, slots=True)
class SkippedSymbol:
    """A symbol of ``exchangeInfo`` left out because it could not be parsed (not a TRADING one)."""

    symbol: str
    status: str
    reason: str


@dataclass(frozen=True, slots=True)
class ExchangeInfoReport:
    """How the last ``exchange_info`` read went, beside the ``ExchangeInfo`` it returned.

    ``info_lag_ms`` is the exchange time now minus ``exchangeInfo.serverTime``. It is an
    observation, not a freshness proof: the field is a fixed stamp (9.3 hours behind on 2026-10-09,
    docs/evidence/phase-2/public-probes.md probe 8; 17.5 hours on 2026-10-10) while the symbols were
    current. None when no usable clock offset existed to compute it.
    """

    symbol_count: int
    skipped: tuple[SkippedSymbol, ...]
    unknown_values: tuple[UnknownEnumValue, ...]
    info_lag_ms: int | None
    weight_limit_adopted: int | None
