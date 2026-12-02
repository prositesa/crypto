"""The generic sbox.sock verbs of SI5 on a served lease: write.status, gate.read,
gate.replace_stop, halt, venue.stop and status; HALT, the venue switch and SBOX_UNSTABLE in
front of the guard (si-design 4.4, 4.5, task SI5)."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import (
    BOOT_A,
    BOOT_B,
    FakeClock,
    Gate,
    limit_entry,
    make_gate,
    own_id,
    reduce_close,
    write_request,
)
from tests.safebox.gate.wirepeer import lease_for, served
from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode
from trader_safebox.gate.journal import WriteAction, WriteKey, WriteState
from trader_safebox.gate.relay import Relay, VerbHandler, serve_sbox
from trader_safebox.gate.server import (
    ConnectionHandler,
    Delivered,
    RiskIncreasingRefused,
    Undelivered,
)
from trader_safebox.gate.stops import HALT_MAIL_LINE, LatchGuard, Stops, UnstableLatch
from trader_safebox.gate.verbs import (
    CANCEL_FOR,
    GateRead,
    Halt,
    LatchMoveGuard,
    MoveGuard,
    ReplaceStop,
    Status,
    VenueStop,
    WriteStatus,
)
from trader_safebox.guard.rules import Lane
from trader_safebox.ledger import URGENT_KINDS, Ledger, LedgerKind
from trader_safebox.wire import GateEffect, GateOutcomeKind, Venue

HOUR_NS = 3_600 * 1_000_000_000


class Increasing:
    """A guard (SI6 stand-in) that admits every request as RISK_INCREASING."""

    def decide(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]:
        del request, canonical
        return GateEffect.RISK_INCREASING, None


class RecordingReader:
    def __init__(self) -> None:
        self.calls: list[venues.CanonicalRequest] = []

    def ready(self, venue: Venue) -> bool:
        del venue
        return True

    def read(
        self, venue: Venue, request: venues.CanonicalRequest, *, sign_basis_ms: int
    ) -> Delivered | Undelivered:
        del venue, sign_basis_ms
        self.calls.append(request)
        return Delivered(200, {}, b"[]")


@dataclass
class World:
    clock: FakeClock
    ledger: Ledger
    stops: Stops
    gate: Gate
    reader: RecordingReader
    reads: GateRead
    directory: Path


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    stops = Stops(ledger, clock)
    gate = make_gate(
        tmp_path / "j",
        clock=clock,
        guard=LatchGuard(RiskIncreasingRefused(), stops, UnstableLatch(None, clock)),
    )
    reader = RecordingReader()
    reads = GateRead(
        clocks=gate.clocks, weights=gate.weights, reader=reader, events=ledger, clock=clock
    )
    yield World(clock, ledger, stops, gate, reader, reads, tmp_path)
    ledger.close()


def sbox(world: World, move: MoveGuard | None = None) -> ConnectionHandler:
    verbs: dict[str, VerbHandler] = {
        "write.status": WriteStatus(world.gate.journal),
        "gate.read": world.reads,
        "gate.replace_stop": ReplaceStop(world.gate.pipeline, move or MoveGuard()),
        "halt": Halt(world.stops),
        "venue.stop": VenueStop(world.stops),
        "status": Status(world.stops, lambda: "KEY_MISSING"),
    }
    return serve_sbox(world.gate.pipeline, Relay(), world.clock, verbs)


# --- write.status ------------------------------------------------------------------------


def test_write_status_answers_the_placement_never_a_later_cancel_or_amend(world: World) -> None:
    journal = world.gate.journal
    cid = own_id("stp", 3)
    key = WriteKey("BINANCE", "USD_M", "BTCUSDT", cid)
    journal.record(key, "p", WriteState.INTENT, action=WriteAction.PLACE)
    journal.record(key, "p", WriteState.SENT, action=WriteAction.PLACE, status=200, body='{"a":1}')
    journal.record(key, "c", WriteState.INTENT, action=WriteAction.CANCEL)
    journal.record(key, "c", WriteState.SENT, action=WriteAction.CANCEL, status=400, body="{}")
    journal.record(key, "m", WriteState.FAULT, action=WriteAction.AMEND, phase="READ")
    lost = own_id("stp", 4)
    with served("sbox.sock", "core", sbox(world)) as core:
        assert core.ask("write.status", {"client_id": cid, "tx2_boot_id": BOOT_B}) == {
            "body": '{"a":1}', "client_id": cid, "kind": "SENT", "status": 200,
        }  # fmt: skip
        assert core.ask("write.status", {"client_id": lost, "tx2_boot_id": BOOT_A}) == {
            "body": None, "client_id": lost, "kind": "NEVER_SENT", "status": None,
        }  # fmt: skip
        answer = core.ask("write.status", {"client_id": lost, "tx2_boot_id": BOOT_B})
        assert answer is not None
        assert answer["kind"] == "UNKNOWN"  # another boot: never NEVER_SENT
        assert core.ask("write.status", {"client_id": lost, "boot": BOOT_A}) is None  # closed


def test_scoped_write_status_binds_the_journal_key_and_preserves_legacy(world: World) -> None:
    journal = world.gate.journal
    cid = own_id("ent", 17)
    original = WriteKey("BINANCE", "USD_M", "ETHUSDT", cid)
    newer = WriteKey("BINANCE", "USD_M", "BTCUSDT", cid)
    for key, body in ((original, '{"symbol":"ETHUSDT"}'), (newer, '{"symbol":"BTCUSDT"}')):
        journal.record(key, cid, WriteState.INTENT, action=WriteAction.PLACE)
        journal.record(key, cid, WriteState.SENT, action=WriteAction.PLACE, status=200, body=body)
    request = {
        "client_id": cid,
        "tx2_boot_id": BOOT_B,
        "venue": "BINANCE",
        "segment": "USD_M",
        "symbol": "ETHUSDT",
    }
    with served("sbox.sock", "core", sbox(world)) as core:
        assert core.ask("write.status", request) == {
            "client_id": cid,
            "kind": "SENT",
            "status": 200,
            "body": '{"symbol":"ETHUSDT"}',
            "venue": "BINANCE",
            "segment": "USD_M",
            "symbol": "ETHUSDT",
        }
        legacy = core.ask("write.status", {"client_id": cid, "tx2_boot_id": BOOT_B})
        assert legacy is not None
        assert legacy["body"] == '{"symbol":"BTCUSDT"}'
        absent = core.ask("write.status", {**request, "symbol": "SOLUSDT"})
        assert absent is not None
        assert absent["kind"] == "UNKNOWN"
        assert core.ask("write.status", {**request, "venue": "BYBIT"}) is None
    # A refused frame closes its admitted lease; each negative needs its own peer.
    with served("sbox.sock", "core", sbox(world)) as core:
        assert core.ask("write.status", {**request, "extra": True}) is None


# --- gate.read ---------------------------------------------------------------------------


def read_payload(target: str, params: dict[str, str] | None = None) -> dict[str, object]:
    key = "path" if target.startswith("/") else "read_id"
    return {
        "request_id": "R1", "venue": "BINANCE", "segment": "USD_M", key: target,
        "params": params or {},
    }  # fmt: skip


@pytest.mark.parametrize("target", ["BN-UM-ORDER-NEW", "BN-UM-ORDER-CANCEL", "BN-UM-LEVERAGE"])
def test_gate_read_never_sends_a_write_row_and_records_suspect(world: World, target: str) -> None:
    with served("sbox.sock", "core", sbox(world)) as core:
        answer = core.ask("gate.read", read_payload(target))
    assert answer is not None
    assert answer["outcome"] == "REFUSED"
    assert answer["refusal"] == {
        "code": "GUARD.ALLOWLIST", "kind": "CATEGORICAL", "retry_after_ms": None,
    }  # fmt: skip
    assert world.reader.calls == []  # zero bytes
    kinds = (LedgerKind.SUSPECT, LedgerKind.GUARD_DISAGREE)
    assert [len(world.ledger.rows(kind)) for kind in kinds] == [1, 1]
    assert LedgerKind.GUARD_DISAGREE in URGENT_KINDS


def test_gate_read_builds_a_get_itself_and_never_takes_a_method(world: World) -> None:
    with served("sbox.sock", "core", sbox(world)) as core:
        answer = core.ask("gate.read", read_payload("/fapi/v1/openOrders", {"symbol": "BTCUSDT"}))
        with_method = {**read_payload("/fapi/v1/openOrders"), "method": "POST"}
        assert core.ask("gate.read", with_method) is None  # outside the closed schema: closed
    assert answer is not None
    assert answer["outcome"] == "SENT"
    (sent,) = world.reader.calls
    assert (sent.method, sent.path, sent.query, sent.body) == (
        "GET", "/fapi/v1/openOrders", "symbol=BTCUSDT", b"",
    )  # fmt: skip


def test_weight_40_and_200_reads_in_a_loop_never_pass_the_core_cap(world: World) -> None:
    sent = refused = 0
    with served("sbox.sock", "core", sbox(world)) as core:
        for number in range(80):
            target = "/fapi/v1/openOrders" if number % 2 else "/fapi/v1/time"
            answer = core.ask("gate.read", read_payload(target))
            assert answer is not None
            if answer["outcome"] == "SENT":
                sent += 1
            else:
                refusal = answer["refusal"]
                assert isinstance(refusal, dict)
                assert refusal["code"] == "GUARD.WEIGHT"
                refused += 1
    now_ms = world.clock.monotonic_ns() // 1_000_000
    use = world.gate.weights._use(Venue.BINANCE, now_ms)
    assert use.used <= 1_200  # rate.ip_weight_fraction 0.5 of the 2,400 pool: the CORE cap
    assert sent > 0
    assert refused > 0
    assert {call.weight for call in world.reader.calls} == {40, 200}
    assert sum(call.weight for call in world.reader.calls) == use.used
    # The BACKSTOP lane (B1-B4) is never refused by G18, whatever core spent.
    backstop = world.gate.weights.check(
        Venue.BINANCE, Lane.BACKSTOP, 1, now_ms=now_ms, open_entry_cancel=False
    )
    assert backstop == (None, None)


def test_at_most_four_reads_in_flight_per_peer(world: World) -> None:
    peer, lease = lease_for("sbox.sock", "core")
    world.reads._busy["core"] = 4
    answer = world.reads(lease, read_payload("/fapi/v1/openOrders"))
    assert answer is not None
    refusal = answer["refusal"]
    assert isinstance(refusal, dict)
    assert refusal["code"] == "GUARD.RATE"
    assert world.reader.calls == []
    lease.close()
    peer.close()


# --- halt, venue.stop, status and the latches ---------------------------------------------


def test_halt_from_the_portal_refuses_risk_increases_never_a_reducing_close(
    world: World,
) -> None:
    with served("sbox.sock", "portal", sbox(world)) as portal:
        assert portal.ask("halt", {}) == {"halted": True}
        status = portal.ask("status", {})
        assert status is not None
        assert status["halt"] is True
    rows = [fields for _, fields in world.ledger.rows(LedgerKind.HALT)]
    assert rows == [{"actor": "HUMAN", "peer": "portal", "verb": "halt"}]
    assert LedgerKind.HALT in URGENT_KINDS
    assert "GO LIVE" in HALT_MAIL_LINE
    refused = world.gate.pipeline.handle(limit_entry(), role="core")
    assert refused.refusal is not None
    assert refused.refusal.code is GuardCode.HALT
    closed = world.gate.pipeline.handle(reduce_close(), role="core")
    assert closed.outcome is GateOutcomeKind.SENT  # never refused because of HALT (4.5)
    assert Stops(world.ledger, world.clock).halted  # restored from the ledger after a restart


def test_core_halts_only_by_forwarding_his_press(world: World) -> None:
    with served("sbox.sock", "core", sbox(world)) as core:
        assert core.ask("halt", {}) is None  # closed, nothing recorded
    with served("sbox.sock", "core", sbox(world)) as core:
        assert core.ask("halt", {"source_verb": "golive"}) is None
    assert world.ledger.rows(LedgerKind.HALT) == []
    with served("sbox.sock", "core", sbox(world)) as core:
        assert core.ask("halt", {"source_verb": "emergency.stop"}) == {"halted": True}
    with served("sbox.sock", "deploy", sbox(world)) as deploy:
        assert deploy.ask("halt", {"source_verb": "live.stop"}) is None  # deploy forwards nothing
    assert [fields for _, fields in world.ledger.rows(LedgerKind.HALT)] == [
        {"actor": "HUMAN", "peer": "core", "verb": "emergency.stop"}
    ]


def test_venue_stop_stops_one_venue_and_never_halts(world: World) -> None:
    with served("sbox.sock", "core", sbox(world)) as core:
        forwarded = {"venue": "BINANCE", "source_verb": "venue.stop"}
        assert core.ask("venue.stop", forwarded) == {"switch": "STOPPED", "venue": "BINANCE"}
    gate = make_gate(
        world.directory / "k",
        clock=world.clock,
        guard=LatchGuard(Increasing(), world.stops, UnstableLatch(None, world.clock)),
    )
    entry = gate.pipeline.handle(limit_entry(), role="core")
    assert entry.refusal is not None
    assert entry.refusal.code is GuardCode.VENUE_STOPPED
    assert not world.stops.halted
    assert world.stops.switch(Venue.OKX).value == "STARTED"
    assert Stops(world.ledger, world.clock).switch(Venue.BINANCE).value == "STOPPED"


def test_sbox_unstable_refuses_every_risk_increase_for_its_hour(tmp_path: Path) -> None:
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    latch = UnstableLatch(clock.now_utc_ns() + HOUR_NS, clock)
    stops = Stops(ledger, clock)
    gate = make_gate(tmp_path / "j", clock=clock, guard=LatchGuard(Increasing(), stops, latch))
    entry = gate.pipeline.handle(limit_entry(), role="core")
    assert entry.refusal is not None
    assert entry.refusal.code is GuardCode.LATCHED
    assert gate.dispatcher.sent == []
    reducing = make_gate(
        tmp_path / "k", clock=clock, guard=LatchGuard(RiskIncreasingRefused(), stops, latch)
    )
    assert reducing.pipeline.handle(reduce_close(), role="core").outcome is GateOutcomeKind.SENT
    clock.advance(HOUR_NS)
    later = gate.pipeline.handle(limit_entry(own_id("ent", 2)), role="core")
    assert later.outcome is GateOutcomeKind.SENT
    ledger.close()


# --- gate.replace_stop -------------------------------------------------------------------


class ProvenMove(MoveGuard):
    """A stand-in for SI6's G14 (6): every move keeps whole cover."""

    def decide_move(
        self, new_stop: wire.WriteRequest, cancel_client_id: str
    ) -> tuple[GateEffect, GuardCode | None]:
        del new_stop, cancel_client_id
        return GateEffect.RISK_REDUCING, None


def stop_order(cid: str) -> wire.WriteRequest:
    return write_request(
        "BN-UM-ALGO-NEW",
        {
            "algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "SELL",
            "type": "STOP_MARKET", "triggerPrice": "58000", "workingType": "MARK_PRICE",
            "priceProtect": "FALSE", "closePosition": "true", "clientAlgoId": cid,
        },
        client_id=cid,
        request_id="MV1",
    )  # fmt: skip


def replace(cid_new: str, cid_old: str) -> dict[str, object]:
    return {
        "request_id": "MV1", "venue": "BINANCE", "cancel_client_id": cid_old,
        "new_stop": json.loads(wire.encode(stop_order(cid_new))),
    }  # fmt: skip


def test_the_stub_refuses_every_move_with_zero_bytes(world: World) -> None:
    with served("sbox.sock", "core", sbox(world)) as core:
        answer = core.ask("gate.replace_stop", replace(own_id("stp", 2), own_id("stp", 1)))
    assert answer is not None
    assert answer["result"] == "REFUSED"
    assert world.gate.dispatcher.sent == []


class LooseMove(MoveGuard):
    """A stand-in for SI6's G14 (6) admitting a move that loosens the stop (not refused)."""

    def decide_move(
        self, new_stop: wire.WriteRequest, cancel_client_id: str
    ) -> tuple[GateEffect, GuardCode | None]:
        del new_stop, cancel_client_id
        return GateEffect.RISK_INCREASING, None


@pytest.mark.parametrize("latch", [GuardCode.HALT, GuardCode.VENUE_STOPPED, GuardCode.LATCHED])
def test_every_latch_refuses_a_loosening_move_never_a_proven_one(
    world: World, latch: GuardCode
) -> None:
    until = world.clock.now_utc_ns() + HOUR_NS if latch is GuardCode.LATCHED else None
    unstable = UnstableLatch(until, world.clock)
    if latch is GuardCode.HALT:
        world.stops.halt(actor="HUMAN", peer="portal", verb="halt")
    elif latch is GuardCode.VENUE_STOPPED:
        world.stops.venue_stop("BINANCE", actor="HUMAN", peer="portal", verb="venue.stop")
    loose = LatchMoveGuard(LooseMove(), world.stops, unstable)
    with served("sbox.sock", "core", sbox(world, loose)) as core:
        answer = core.ask("gate.replace_stop", replace(own_id("stp", 2), own_id("stp", 1)))
    assert answer is not None
    assert answer["result"] == "REFUSED"
    assert answer["place"]["refusal"]["code"] == latch.value  # type: ignore[index]
    assert world.gate.dispatcher.sent == []  # the steps of a move never reach LatchGuard
    old, new = own_id("stp", 3), own_id("stp", 4)
    world.gate.journal.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", old), "p", WriteState.SENT,
        action=WriteAction.PLACE, status=200, body="{}",
    )  # fmt: skip
    proven = LatchMoveGuard(ProvenMove(), world.stops, unstable)
    with served("sbox.sock", "core", sbox(world, proven)) as core:
        moved = core.ask("gate.replace_stop", replace(new, old))
    assert moved is not None
    assert moved["result"] == "MOVED", moved  # a risk-reducing move is never latched (4.5)
    assert len(world.gate.dispatcher.sent) == 2


def test_a_proven_move_places_first_then_cancels_the_old_stop(world: World) -> None:
    old, new = own_id("stp", 1), own_id("stp", 2)
    world.gate.journal.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", old), "p", WriteState.SENT,
        action=WriteAction.PLACE, status=200, body="{}",
    )  # fmt: skip
    with served("sbox.sock", "core", sbox(world, ProvenMove())) as core:
        answer = core.ask("gate.replace_stop", replace(new, old))
    assert answer is not None
    assert answer["result"] == "MOVED", answer
    sent = [request for _, request, _, _ in world.gate.dispatcher.sent]
    assert [(r.method, r.path) for r in sent] == [
        ("POST", "/fapi/v1/algoOrder"), ("DELETE", "/fapi/v1/algoOrder"),
    ]  # fmt: skip  # the new stop first; the old one is cancelled only after it
    assert f"clientAlgoId={old}" in sent[1].query + sent[1].body.decode()
    assert CANCEL_FOR["BN-UM-ALGO-NEW"][0] == "BN-UM-ALGO-CANCEL"


def test_a_refused_placement_cancels_nothing(world: World) -> None:
    world.gate.dispatcher.answer = Delivered(400, {}, b'{"code":-4130}')
    with served("sbox.sock", "core", sbox(world, ProvenMove())) as core:
        answer = core.ask("gate.replace_stop", replace(own_id("stp", 2), own_id("stp", 1)))
    assert answer is not None
    assert answer["result"] == "NOT_MOVED"
    assert len(world.gate.dispatcher.sent) == 1  # the placement only: both stops stay


def test_a_move_naming_its_own_id_or_another_request_id_closes(world: World) -> None:
    same = own_id("stp", 2)
    with served("sbox.sock", "core", sbox(world, ProvenMove())) as core:
        assert core.ask("gate.replace_stop", replace(same, same)) is None
    payload = replace(own_id("stp", 2), own_id("stp", 1))
    payload["request_id"] = "OTHER"
    with served("sbox.sock", "core", sbox(world, ProvenMove())) as core:
        assert core.ask("gate.replace_stop", payload) is None
    assert world.gate.dispatcher.sent == []


def test_status_answers_the_release_suspect(world: World) -> None:
    world.stops.rollback_parent("rel-7", actor="HUMAN_SAFEBOX")
    with served("sbox.sock", "deploy", sbox(world)) as deploy:
        answer = deploy.ask("status", {})
    assert answer is not None
    suspect = answer["release_suspect"]
    assert isinstance(suspect, dict)
    assert (suspect["release_id"], suspect["trigger"]) == ("rel-7", "R3")
