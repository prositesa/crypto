"""MV17/MV18 review: judge a PARSED venue stop row with the engine's and recon's own cover rules.

The recon reads hand a ``VenueAlgo`` to two judges that decide whether a position is protected:
``exec_machine`` (``_position_cover``) and ``recon_model`` (``protection_join``). These helpers run
both on a row the Bybit or OKX reader produced, so a reader that reports quantity cover as
whole-position cover (or no cover at all) fails here, not in production.
"""

from dataclasses import replace
from decimal import Decimal

from tests.unit.execution import test_venue_models as native
from tests.unit.execution.test_trade_table import trade
from tests.unit.recon import test_compare as f
from tests.unit.recon.test_decisions import stop, stop_fact
from trader_domain import recon_model as recon
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.exchange_models import MarginType
from trader_domain.exec_machine import ProtectionReadState, _position_cover
from trader_domain.risk_intent import WorkingType
from trader_domain.risk_verdict import StopPlan
from trader_domain.venue_models import VenueAlgo, VenuePosition
from trader_domain.venues import InstrumentKey, venue_of

MARK = Decimal(100)
PLAN_TRIGGER = Decimal(80)


def venue_long(segment: ContractVenue, symbol: str, quantity: Decimal) -> VenuePosition:
    """A long of ``quantity`` on the venue segment, mark 100, liquidation 50."""
    return VenuePosition(
        scope=native.scope(segment),
        key=InstrumentKey(segment, symbol),
        family=ContractFamily.CRYPTO_PERPETUAL,
        signed_quantity=quantity,
        qty_unit=quantity_unit_of(segment),
        entry_price=MARK,
        mark_price=MARK,
        liquidation_price=Decimal(50),
        leverage=2,
        margin_type=MarginType.ISOLATED,
        margin_asset="USDT",
        unrealized_pnl=Decimal(0),
        update_time_ms=None,
    )


def engine_cover(row: VenueAlgo, position: VenuePosition) -> tuple[ProtectionReadState, Decimal]:
    """exec_machine's cover of ``position`` by the parsed row (the plan's stop at 80, quantity)."""
    assert venue_of(position.key.segment) is row.scope.venue_id
    plan = StopPlan(
        order_type="STOP_MARKET",
        trigger_price=PLAN_TRIGGER,
        working_type=WorkingType.MARK_PRICE,
        close_position=False,
        quantity=abs(position.signed_quantity),
    )
    return _position_cover(position, (row,), plan)


def recon_kind(row: VenueAlgo, position_quantity: Decimal) -> recon.ProtectionKind:
    """recon_model's verdict on a held long of ``position_quantity`` protected by a stop with the
    parsed row's cover fields (close_position, reduce_only, quantity); every other field is the
    recon fixture's valid own stop, so only the cover decides."""
    own = stop(
        quantity=row.quantity,
        close_position=row.close_position,
        reduce_only=row.reduce_only,
    )
    held = f.held(signed_quantity=position_quantity)
    local = f.local(
        positions=(held,),
        journal_clients=frozenset({f.binding(), f.binding(own.client_id or "")}),
        stop_facts=(stop_fact(own),),
        trades=(replace(trade(), filled_quantity=position_quantity),),
    )
    read = f.read(
        segments=(
            f.packet(positions=f.capture((held,)), algos=f.capture((own,))),
            f.packet(scope=native.scope(ContractVenue.COIN_M)),
        )
    )
    return recon.protection_join(local, read, f.KEY).kind
