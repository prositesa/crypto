"""P5 E13 AccountReader (H5-04): the reconciled projection, and nothing older than its age.

The projection is Codex's ``build_account_state`` of the latest FULL read (every native
exposure; no zero wallet, entry or leverage default); this reader keeps it with the monotonic
moment of its read and answers None (CALC_FAILURE upstream) when it is missing, could not be
built, or is older than recon.account_max_age_ms.
"""

from decimal import Decimal
from typing import TYPE_CHECKING

from tests.unit.recon.e13_support import ReconRig, recon_rig
from trader.recon.account import ReconAccountReader
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.recon_model import (
    AccountLifetime,
    AccountProjection,
    AccountProjectionFacts,
    PositionRiskFact,
    ReadSet,
)
from trader_domain.risk_inputs import HeldPosition, PoolBalance
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader_domain.venue_models import VenueBalance, VenuePosition

D = Decimal
NS = 1_000_000_000


class Facts:
    """The supplemental facts of one read: pools from its balances, and each open position
    with its isolated wallet (the reconciled account read's own field)."""

    def __init__(self, wallet: Decimal) -> None:
        self.wallet = wallet

    def facts(self, read: ReadSet) -> AccountProjectionFacts | None:
        pools: list[PoolBalance] = []
        positions: list[PositionRiskFact] = []
        for packet in read.segments:
            balances = packet.balances
            if balances is not None and balances.result.snapshot is not None:
                rows: tuple[VenueBalance, ...] = balances.result.snapshot
                pools.extend(
                    PoolBalance(
                        venue=packet.scope.segment,
                        asset=row.asset,
                        wallet_balance=row.wallet_balance,
                        margin_balance=row.wallet_balance,
                        available_balance=row.available_balance or row.wallet_balance,
                    )
                    for row in rows
                )
            held = packet.positions
            if held is None or held.result.snapshot is None:
                return None
            open_rows: tuple[VenuePosition, ...] = held.result.snapshot
            for row in open_rows:
                if not row.signed_quantity or row.entry_price is None or row.leverage is None:
                    continue
                positions.append(
                    PositionRiskFact(
                        packet.scope,
                        HeldPosition(
                            symbol=row.key.symbol,
                            venue=row.key.segment,
                            direction=PositionDirection.LONG
                            if row.signed_quantity > 0
                            else PositionDirection.SHORT,
                            quantity=abs(row.signed_quantity),
                            entry_price=row.entry_price,
                            liquidation_price=row.liquidation_price,
                            margin_type=MarginType.ISOLATED,
                            leverage=row.leverage,
                            isolated_wallet=self.wallet,
                            margin_asset=row.margin_asset,
                            stop_price=None,
                            trade_ref=None,
                        ),
                    )
                )
        return AccountProjectionFacts(
            book=read.book,
            venue_id=read.venue_id,
            observed_mono_ns=read.observed_mono_ns,
            as_of_utc_ns=read.as_of_utc_ns,
            lifetime=AccountLifetime.PROCESS_LOCAL,
            lifetime_source="simulation-account",
            pools=tuple(pools),
            positions=tuple(positions),
            working_entries=(),
        )


def projected(rig: ReconRig) -> None:
    rig.recon._projection = Facts(D(600))


def test_the_reconciled_account_is_served_and_goes_stale_after_its_age() -> None:
    rig = recon_rig()
    rig.local.trade_id = "trd_" + "0" * 26  # a journal trade id (the E12 rig's is a label)
    projected(rig)
    rig.full(boot=True)
    account = rig.account.account(RiskBook.SIMULATION, VenueId.BINANCE)
    assert account is not None, (
        rig.recon.incidents,
        rig.account.missing(RiskBook.SIMULATION, VenueId.BINANCE),
    )
    assert any(p.symbol == "BTCUSDT" and p.quantity == D("0.030") for p in account.positions)
    rig.advance_s(9)
    assert rig.account.account(RiskBook.SIMULATION, VenueId.BINANCE) is not None
    rig.advance_s(2)
    # older than recon.account_max_age_ms (10 s): CALC_FAILURE upstream, never an old account
    assert rig.account.account(RiskBook.SIMULATION, VenueId.BINANCE) is None
    rig.full()
    assert rig.account.account(RiskBook.SIMULATION, VenueId.BINANCE) is not None


def test_no_facts_or_no_read_is_no_account() -> None:
    clock = ManualClock(1_800_000_000_000_000_000, 5 * NS)
    reader = ReconAccountReader(clock=clock, max_age_ms=10_000)
    assert reader.account(RiskBook.LIVE, VenueId.BINANCE) is None
    assert reader.missing(RiskBook.LIVE, VenueId.BINANCE) == ("NO_RECONCILED_READ",)
    reader.update(RiskBook.LIVE, VenueId.BINANCE, AccountProjection(None, ("pools",)), 5 * NS)
    assert reader.account(RiskBook.LIVE, VenueId.BINANCE) is None
    assert reader.missing(RiskBook.LIVE, VenueId.BINANCE) == ("pools",)
    reader.update(RiskBook.LIVE, VenueId.BINANCE, AccountProjection(None, ("older",)), 4 * NS)
    assert reader.missing(RiskBook.LIVE, VenueId.BINANCE) == ("pools",)  # never an older one
    reader.forget(RiskBook.LIVE, VenueId.BINANCE)
    assert reader.age_ns(RiskBook.LIVE, VenueId.BINANCE) is None
