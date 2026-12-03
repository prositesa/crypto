"""Original-engine shadow orchestration controls."""

import asyncio
from collections.abc import Awaitable
from dataclasses import replace
from decimal import Decimal

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.sim import NOW, order, profile
from trader.shadow.ledger import ShadowBatch, ShadowLedger
from trader.shadow.runtime import (
    ShadowCapital,
    ShadowCaps,
    ShadowEngine,
    ShadowModel,
    ShadowRunSpec,
    ShadowStudy,
    simulation_key,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.paper_queue import QueuePolicy
from trader_domain.risk_intent import IntentAction, IntentKey, RiskBook, trade_intent_id
from trader_domain.shadow_admission import ShadowWork
from trader_domain.shadow_thinning import ShadowInstance, governor_decision
from trader_domain.venue_models import OrderRequest, VenueCapabilities, VenueScope
from trader_domain.venue_profile import VenueProfile

D = Decimal
DEADLINE = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
RUN = governor_decision(1, 50)


async def bounded[T](operation: Awaitable[T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await operation


def run_scenario(scenario: Awaitable[None]) -> None:
    asyncio.run(bounded(scenario))


class Sink:
    def __init__(self) -> None:
        self.batches: list[ShadowBatch] = []
        self.fail = False
        self.block = False
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.deadlines: list[int] = []

    async def append(self, batch: ShadowBatch, *, deadline_ns: int) -> None:
        self.deadlines.append(deadline_ns)
        if self.block:
            self.entered.set()
            await bounded(self.release.wait())
        if self.fail:
            raise OSError("original Store append failed")
        self.batches.append(batch)


def key(version: str, *, action: IntentAction = IntentAction.ENTER_LONG) -> IntentKey:
    return IntentKey(
        strategy_version_id=version,
        book=RiskBook.LIVE,
        venue=profile().key.segment,
        symbol="BTCUSDT",
        action=action,
        trade_ref="NEW",
        target_ref="NONE",
        trigger_ref="opp_01JC0000000000000000000000",
        leg=0,
    )


def study(*, forward_only: bool = False, haircut: str = "1", inverse: bool = False) -> ShadowStudy:
    original = profile(inverse=inverse)
    selected = VenueProfile.model_validate(
        {
            **dict(original),
            "maker_queue": QueuePolicy("STRESS", D(1), original.quantity_step),
        },
        strict=True,
    )
    capital = ShadowCapital(D(2), D(1), 10) if inverse else ShadowCapital(D(100000), D(10000), 10)
    original_key = IntentKey.model_validate(
        {
            **dict(key("brk_vol@v1.2#9f3a1c22")),
            "venue": original.key.segment,
            "symbol": original.key.symbol,
        },
        strict=True,
    )
    champion = ShadowRunSpec(
        "champion",
        "original",
        ShadowInstance.SH_1,
        original_key,
        D("0.1") if inverse else D(10),
        selected,
        capital,
        forward_only,
    )
    challenger = replace(
        champion,
        run_ref="challenger",
        lineage_ref="variant",
        instance=ShadowInstance.SH_2,
        intent_key=IntentKey.model_validate(
            {**dict(original_key), "strategy_version_id": "brk_vol@v1.3#9f3a1c22"}, strict=True
        ),
    )
    return ShadowStudy(
        "study",
        "cluster",
        NOW // 1_000_000,
        "original-window",
        NOW,
        ShadowWork.LIVE_FORWARD,
        ShadowModel("original-cost-v1", D(haircut)),
        champion,
        (challenger,),
    )


def engine(sink: Sink, source_clock: ManualClock) -> ShadowEngine:
    return ShadowEngine(
        ShadowLedger("original-session", sink),
        ShadowCaps(4, 6, "native-receipt"),
        lifetime_clock=source_clock,
    )


def paper_profile(selected: VenueProfile) -> VenueProfile:
    scope = VenueScope.model_validate(
        {**dict(selected.capabilities.scope), "book": RiskBook.PAPER}, strict=True
    )
    caps = VenueCapabilities.model_validate(
        {**dict(selected.capabilities), "scope": scope}, strict=True
    )
    return VenueProfile.model_validate({**dict(selected), "capabilities": caps}, strict=True)


def request(
    run: ShadowRunSpec, *, close: bool = False, paper: bool = False
) -> tuple[IntentKey, OrderRequest]:
    from trader_domain.exchange_models import Side  # noqa: PLC0415 -- Explicit fixture data.
    from trader_domain.paper_twin import paper_twin_key  # noqa: PLC0415 -- Explicit original twin.

    original = IntentKey.model_validate(
        {
            **dict(run.intent_key),
            "action": IntentAction.CLOSE if close else IntentAction.ENTER_LONG,
        },
        strict=True,
    )
    target = paper_twin_key(original) if paper else simulation_key(original)
    dispatch = DispatchKey(trade_intent_id(target), DispatchPurpose.PRIMARY, 0, 0)
    selected = paper_profile(run.profile) if paper else run.profile
    template = order(run.profile, side=Side.SELL if close else Side.BUY, reduce_only=close)
    return original, OrderRequest.model_validate(
        {
            **dict(template),
            "scope": selected.capabilities.scope,
            "dispatch_key": dispatch,
            "client_id": client_id(
                dispatch,
                ClientIdRole.CLS if close else ClientIdRole.ENT,
                BookLetter.PAPER if paper else BookLetter.SIMULATION,
                run.profile.key.segment,
                0,
            ),
        },
        strict=True,
    )


def clock() -> ManualClock:
    return ManualClock(NOW)
