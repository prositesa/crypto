"""Original Core read pool and close consume a distinct local custody payload.

The declared frame link is protocol DATA, not a kernel peer or installed-image proof.
"""

from __future__ import annotations

import asyncio

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.base.sbox_verbs import (
    FrameLink,
    LinkFailureError,
    SboxGateReader,
    decode_read_answer,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.custody_inventory import CustodyState
from trader_domain.guard_wire import GateOutcomeKind


def _answer(*, request_id: str = "custody-1", state: str = "ABSENT") -> bytes:
    return canonical_bytes(
        {
            "v": 1,
            "verb": "gate.read",
            "payload": {
                "kind": "custody.inventory",
                "version": 1,
                "request_id": request_id,
                "venues": [
                    {"venue": name, "state": state}
                    for name in ("BINANCE", "BYBIT", "OKX", "KRAKEN")
                ],
            },
        }
    )


def _exchange_answer() -> bytes:
    return canonical_bytes(
        {
            "v": 1,
            "verb": "gate.read",
            "payload": {
                "request_id": "custody-1",
                "outcome": "SENT",
                "sent": {"status": 200, "rate_headers": {}, "body": "[]", "sign_ts": 1},
                "refusal": None,
                "not_ready": None,
                "fault_phase": None,
            },
        }
    )


class DeclaredLink:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.sent: list[bytes] = []
        self.close_calls = 0
        self.closing = asyncio.Event()
        self.release = asyncio.Event()
        self.release.set()
        self.finished = False
        self.advance: tuple[ManualClock, int] | None = None

    async def send(self, body: bytes) -> None:
        self.sent.append(body)

    async def receive(self) -> bytes:
        if self.advance is not None:
            clock, amount = self.advance
            clock.advance_ns(amount)
        return self.body

    async def close(self) -> None:
        self.close_calls += 1
        self.closing.set()
        await self.release.wait()
        self.finished = True


class DeclaredOpener:
    def __init__(self, link: DeclaredLink) -> None:
        self.link = link
        self.deadlines: list[int] = []

    async def open(self, *, deadline_ns: int) -> FrameLink:
        self.deadlines.append(deadline_ns)
        return self.link


def test_inventory_uses_the_same_opener_and_original_deadline_without_a_signed_result() -> None:
    async def scenario() -> None:
        link = DeclaredLink(_answer())
        opener = DeclaredOpener(link)
        reader = SboxGateReader(opener, ManualClock(0))
        deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        result = await reader.custody_inventory("custody-1", deadline_ns=deadline)
        assert all(row.state is CustodyState.ABSENT for row in result.venues)
        assert opener.deadlines == [deadline]
        assert len(link.sent) == 1
        assert loads_strict(link.sent[0]) == {
            "v": 1,
            "verb": "gate.read",
            "payload": {
                "request_id": "custody-1",
                "venue": "BINANCE",
                "segment": "USD_M",
                "read_id": "CORE-CUSTODY-V1",
                "params": {},
            },
        }
        assert link.close_calls == 1
        assert link.finished
        assert reader._open == 0

    asyncio.run(scenario())


def test_inventory_rechecks_the_original_receipt_cutoff() -> None:
    async def scenario() -> None:
        clock = ManualClock(0)
        deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        link = DeclaredLink(_answer())
        link.advance = clock, deadline
        opener = DeclaredOpener(link)
        reader = SboxGateReader(opener, clock)
        with pytest.raises(LinkFailureError, match="SBOX_LINK_READ_DEADLINE"):
            await reader.custody_inventory("custody-1", deadline_ns=deadline)
        assert opener.deadlines == [deadline]
        assert link.close_calls == 1
        assert link.finished

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "body",
    [
        _answer(request_id="foreign"),
        _exchange_answer(),
    ],
)
def test_foreign_or_exchange_payload_never_becomes_local_custody(body: bytes) -> None:
    if body == _exchange_answer():
        assert decode_read_answer(body, "custody-1").outcome is GateOutcomeKind.SENT

    async def scenario() -> None:
        link = DeclaredLink(body)
        reader = SboxGateReader(DeclaredOpener(link), ManualClock(0))
        with pytest.raises(LinkFailureError, match="SBOX_LINK_READ_PROTOCOL"):
            await reader.custody_inventory(
                "custody-1", deadline_ns=FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            )
        assert link.close_calls == 1
        assert link.finished

    asyncio.run(scenario())


def test_cancelled_inventory_observer_keeps_original_close_and_pool_slot() -> None:
    async def scenario() -> None:
        link = DeclaredLink(_answer())
        link.release.clear()
        reader = SboxGateReader(DeclaredOpener(link), ManualClock(0))
        task = asyncio.create_task(
            reader.custody_inventory(
                "custody-1", deadline_ns=FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            )
        )
        try:
            await asyncio.wait_for(link.closing.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            task.cancel("only the observer")
            turn = asyncio.Event()
            asyncio.get_running_loop().call_soon(turn.set)
            await turn.wait()
            assert reader._open == 1
            assert not link.finished
        finally:
            link.release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert reader._open == 0
        assert link.close_calls == 1
        assert link.finished

    asyncio.run(scenario())
