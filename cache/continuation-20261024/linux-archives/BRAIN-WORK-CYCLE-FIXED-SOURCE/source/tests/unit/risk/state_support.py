"""Explicit snapshots for the scoped R8 state tests; no real store, clock or venue."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

from tests.safebox import samples
from tests.unit.risk.input_support import make_outcome
from trader_domain import guard_wire
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import TradeOutcome
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import RiskObservation, RiskState
from trader_domain.venues import VenueId
from trader_safebox import wire

D = Decimal
NOW = 10 * NS_PER_S


def state(**changes: Any) -> RiskState:
    fields: dict[str, Any] = {
        "book": RiskBook.PAPER,
        "scope": RiskScope.of_venue(VenueId.BINANCE),
        "equity": D(200),
        "durable": False,
        "now_ns": NOW,
    }
    fields.update(changes)
    return RiskState.start(**fields)


def observation(**changes: Any) -> RiskObservation:
    return RiskObservation(**{"now_ns": NOW, "equity": D(200), **changes})


def outcome(index: int, result: str, **changes: Any) -> TradeOutcome:
    return make_outcome(
        **{
            "trade_ref": f"trd_{index:026d}",
            "book": RiskBook.PAPER,
            "venue": ContractVenue.USD_M,
            "r_net": D(result),
            "opened_utc_ns": NOW,
            "closed_utc_ns": NOW + index,
            **changes,
        }
    )


def guard(**changes: Any) -> guard_wire.GuardFacts:
    # The SI0 fixture already covers every field of the wire. Decode its bytes through L0,
    # then replace all stateful fields relevant here with an explicitly quiet snapshot.
    base = guard_wire.decode(guard_wire.GuardFacts, wire.encode(samples.guard_facts()))
    quiet = replace(
        base.venues[VenueId.BINANCE],
        entry_blocked=False,
        block_reasons=(),
        stale=False,
        daily_latch=False,
        drawdown_rest_until_ns=None,
        fast_latch=False,
    )
    base = replace(
        base,
        venues=dict.fromkeys(VenueId, quiet),
        total_latch=False,
        fast_latch_total=False,
        sbox_unstable=False,
        human_resumes=(),
        facts_seq=1,
        as_of_ns=NOW,
    )
    return replace(base, **changes)
