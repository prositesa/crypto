"""P5 H5 killing tests of the recon area: survivors and zero-credit rows of rows/recon.json.

Owner document: .cache/p5-design/PLAN.md H5 (one line per mutation with its killing test) and
the kill rules of E2's clarification (~1179). Each test exercises the real behaviour the row's
fault breaks (never the mutant's text); the row's ``killing`` list names it. Written by a
non-author of the code under test.

* M5-50 (E13 FT18): the designated test_recon test finds the orphan's cancel with ``next()``,
  so a mutant that drops the cancel raises StopIteration there (zero credit); this one asserts it.
* M5-55-E13 (E13 FT19 adoption): the designated test's liquidated pass already carries the
  verdicts' own EXCHANGE_FAULT, so it cannot see the LIQUIDATION input dropped; this one can.
* E9R-U9, E9R-U10, E9R-S2, E9R-R6 (E9/E8 review survivors, C:/Users/NSDAA/CRYPTO/.cache/
  claude-85437152/r6/e9-e8-review/mut.log), re-derived on the current stream and read sources.
* MV17R-M20, MV17R-M23 (MV17/MV18 review survivors, .../r6/mv17-review/mutants-run.log).
"""

import asyncio
import contextlib
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.adapters.binance import test_recon_reads as rr
from tests.unit.adapters.binance import test_user_stream as us
from tests.unit.adapters.gate_face_support import OKX, key
from tests.unit.adapters.okx import test_signed_reads as okx_reads
from tests.unit.adapters.read_support import LoopbackReader, okx_data
from tests.unit.execution.e12_support import TRADE_ID
from tests.unit.recon.e13_support import foreign_like, recon_rig, resting_entry
from trader.adapters.base.sbox_verbs import (
    GateReadRequest,
    StreamItemKind,
    VerbRefusedError,
    decode_stream_item,
)
from trader.adapters.base.user_stream import BUFFER_CAP
from trader.adapters.binance.recon_reads import JOIN_LOOKUPS_MAX
from trader.adapters.okx.recon_reads import algo_shape
from trader_domain.guard_wire import GateOutcome
from trader_domain.okx_write import contracts_from_base
from trader_domain.outcomes import OutcomeClass
from trader_domain.user_events import StreamState, StreamStateCause, UserEvent
from trader_domain.venue_models import AlgoType, VenueFill, VenueResult
from trader_domain.venues import VenueId

NS: Final = 1_000_000_000
FOREIGN_CID: Final = "web_FOREIGN_1"
ORDER_BY_ID: Final = "BN-UM-R-ORDER"
FEED_CHUNK: Final = 500


# --- M5-50: an orphan entry of ours is cancelled by its own id; a foreign order never ----------


def test_m5_50_an_orphan_entry_of_ours_is_cancelled_by_its_own_id_never_the_foreign() -> None:
    """RC-FT18: an own resting entry with no journal row (an old backup) is a D14 orphan,
    cancelled by its own client id; a foreign order beside it is never named by any request."""
    rig = recon_rig(wrap=True)
    orphan = resting_entry(rig.venue, serial=7, price="80000.00")
    rows = asyncio.run(rig.venue.working_orders(rig.key, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    natives = [row for row in rows.snapshot if row.client_id == orphan.client_id]
    assert len(natives) == 1
    rig.reader().extra_orders = [foreign_like(natives[0], client_id=FOREIGN_CID, order_id="F-1")]
    result = rig.full(boot=True)
    assert result.durability_violation
    writes = rig.writes()
    assert ("cancel_order", orphan.client_id) in writes
    assert all(cid != FOREIGN_CID for _, cid in writes)
    assert all(call.client_id != FOREIGN_CID for call in rig.venue.log)


# --- M5-55-E13: a LIQUIDATION closure alone is an EXCHANGE_FAULT trip input -----------------


def test_m5_55_e13_a_liquidation_closure_alone_is_an_exchange_fault_input() -> None:
    """PLAN 7.8 (U7): a LIQUIDATION closure of our trade is an EXCHANGE_FAULT trip input of the
    pass even when the read's own verdicts carry none; any other closure is not."""
    rig = recon_rig()
    rig.full(boot=True)
    rig.advance_s(1)
    quiet = rig.full()
    assert quiet.consistent
    assert not quiet.verdicts.exchange_fault
    assert not quiet.exchange_fault
    assert replace(quiet, closures=((TRADE_ID, "LIQUIDATION"),)).exchange_fault
    for reason in ("ADL", "STOP_LOSS_HIT", "EXTERNAL_CLOSE"):
        assert not replace(quiet, closures=((TRADE_ID, reason),)).exchange_fault, reason


# --- E9R-U9 / U10: a gap drops the old epoch's buffer; an overflowing hold is a gap ----------


def test_e9r_u9_a_gap_drops_the_old_epochs_buffer_and_releases_only_the_new_one() -> None:
    """Events held in an epoch whose FULL run never completed were never delivered: after a
    gap the new epoch's FULL run reads them, so its release lets only the later events flow."""

    async def scenario() -> tuple[list[UserEvent], int, int]:
        link = us.MemoryLink()
        user = us.stream(us.MemoryOpener(link))
        events = user.events()
        await us.next_event(events)  # OPENED: the first epoch buffers until its FULL run
        first = user.epoch
        link.frame(us.order_frame(1))
        link.frame(us.order_frame(2))
        pending = asyncio.ensure_future(us.next_event(events))
        await asyncio.sleep(0.2)
        assert not pending.done()  # 1 and 2 are held
        link.gap()
        lost = await pending
        reopened = await us.next_event(events)
        second = user.epoch
        link.frame(us.order_frame(3))
        pending = asyncio.ensure_future(us.next_event(events))
        await asyncio.sleep(0.2)
        assert not pending.done()  # 3 is held in the new epoch
        assert user.release(second)
        after = await pending
        user.close()
        return [lost, reopened, after], first, second

    (lost, reopened, after), first, second = asyncio.run(scenario())
    assert isinstance(lost, StreamState)
    assert lost.connected is False
    assert isinstance(reopened, StreamState)
    assert reopened.connected is True
    assert second == first + 1
    assert us.order_ids([after]) == ["3"]  # 1 and 2 belong to the old epoch: dropped


def test_e9r_u10_a_held_buffer_overflow_is_a_gap_never_an_unbounded_hold() -> None:
    """BUFFER_CAP + 1 events arrive while the FULL run is pending: the buffer is dropped as a
    new gap (STALE, then a new buffering epoch on the same subscription)."""

    async def scenario() -> tuple[list[UserEvent], int, int]:
        link = us.MemoryLink()
        opener = us.MemoryOpener(link)
        user = us.stream(opener, silence_s=60.0, ping_s=1.0)
        events = user.events()
        await us.next_event(events)  # OPENED: held, nothing is ever released here
        first = user.epoch
        pending = asyncio.ensure_future(us.next_event(events, 30.0))
        # Fed in chunks the consumer takes into its held buffer one by one, so the hub's own
        # SUBSCRIBER_QUEUE_CAP backlog gap never fires: only the held buffer can fill.
        for start in range(1, BUFFER_CAP + 1, FEED_CHUNK):
            for serial in range(start, min(start + FEED_CHUNK, BUFFER_CAP + 1)):
                link.frame(us.order_frame(serial))
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.2)
        assert not pending.done()  # BUFFER_CAP events held: at the cap, no gap yet
        link.frame(us.order_frame(BUFFER_CAP + 1))
        got: list[UserEvent] = []
        with contextlib.suppress(TimeoutError):
            got.append(await pending)
            got.append(await us.next_event(events, 5.0))
        epoch = user.epoch
        user.close()
        assert opener.opened == [link]  # the gap needed no reconnect
        return got, first, epoch

    got, first, epoch = asyncio.run(scenario())
    states = [(event.connected, event.cause) for event in got if isinstance(event, StreamState)]
    assert states == [(False, StreamStateCause.DISCONNECTED), (True, StreamStateCause.OPENED)]
    assert len(got) == 2  # no held event leaked out
    assert epoch == first + 1


# --- E9R-S2: the per-venue decoder refuses another venue's GAP ------------------------------


def test_e9r_s2_a_gap_of_another_venue_is_refused_by_the_per_venue_decoder() -> None:
    with pytest.raises(VerbRefusedError):
        decode_stream_item(us.item({"gap": "BYBIT", "seq": 1}), VenueId.BINANCE)
    own = decode_stream_item(us.item({"gap": "BINANCE", "seq": 1}), VenueId.BINANCE)
    assert own.kind is StreamItemKind.GAP


# --- E9R-R6: a fill join needing more than JOIN_LOOKUPS_MAX order lookups is partial ----------


class _LookupGate(rr.GoldenGate):
    """allOrders shows none of the traded orders, so each needs its own query by id."""

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        if request.read_id == ORDER_BY_ID:
            self.requests.append(request)
            order_id = int(dict(request.params)["orderId"])
            return rr.sent(request.request_id, dict(rr.ALL_ORDERS[0], orderId=order_id))
        return await super().read(request, deadline_ns=deadline_ns)


def _join(missing: int) -> tuple[_LookupGate, VenueResult[tuple[VenueFill, ...]]]:
    trades = [dict(rr.TRADES[0], id=100 + n, orderId=1000 + n) for n in range(missing)]
    gate = _LookupGate({"BN-UM-R-USER-TRADES": trades, "BN-UM-R-ALL-ORDERS": []})
    answer = rr.run(
        rr.reads(rr.UM, gate).fills_since(
            rr.BTC_UM, 1_790_000_000_000, until_ms=1_790_000_001_000, deadline_ns=rr.DEADLINE
        )
    )
    return gate, answer


def test_e9r_r6_a_fill_join_beyond_its_lookup_bound_is_partial_and_sends_no_lookup() -> None:
    gate, answer = _join(JOIN_LOOKUPS_MAX + 1)
    assert answer.outcome.rule == "read:partial_page"
    assert answer.snapshot is None
    assert ORDER_BY_ID not in [request.read_id for request in gate.requests]
    gate, answer = _join(JOIN_LOOKUPS_MAX)  # at the bound every order is looked up by id
    assert answer.outcome.outcome_class is OutcomeClass.ACCEPTED, answer.outcome
    assert answer.snapshot is not None
    assert len(answer.snapshot) == JOIN_LOOKUPS_MAX
    assert [r.read_id for r in gate.requests].count(ORDER_BY_ID) == JOIN_LOOKUPS_MAX


# --- MV17R-M20 / M23: OKX sizing and the protective-stop read ------------------------------


def test_mv17r_m20_okx_contracts_below_min_size_are_never_a_size() -> None:
    """MV18: floor(base / contract_value / lotSz) x lotSz, None below minSz (never sent)."""
    one, lot, min_size = Decimal("0.01"), Decimal(1), Decimal(10)
    assert contracts_from_base(Decimal("0.05"), one, lot, min_size) is None
    assert contracts_from_base(Decimal("0.0999"), one, lot, min_size) is None
    assert contracts_from_base(Decimal("0.1"), one, lot, min_size) == Decimal(10)


def test_mv17r_m23_a_two_sided_conditional_is_never_read_as_our_protective_stop() -> None:
    """Only a one-sided conditional is a stop or a take-profit: a conditional carrying both an
    SL and a TP leg (a net SL+TP order) is kept as UNKNOWN, never as our protective stop."""
    both = okx_reads.algo_row(
        "conditional",
        slTriggerPx="80",
        tpTriggerPx="130",
        slTriggerPxType="mark",
        tpTriggerPxType="mark",
    )
    assert algo_shape(both)[0] is AlgoType.UNKNOWN

    def handler(_target: str, params: Mapping[str, str]) -> tuple[int, object]:
        return 200, okx_data([both] if params["ordType"] == "conditional" else [])

    reader = LoopbackReader(handler)
    result = asyncio.run(
        okx_reads.recon(reader).working_algos(key(OKX), deadline_ns=okx_reads.DEADLINE)
    )
    assert result.snapshot is not None
    assert [algo.algo_type for algo in result.snapshot] == [AlgoType.UNKNOWN]
