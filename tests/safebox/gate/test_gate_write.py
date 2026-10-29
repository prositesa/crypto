"""The gate.write order: refusals send zero bytes and write no row; outcomes and journal (SI5)."""

import json
import sys
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import (
    BOOT_A,
    FakeClock,
    RecordingDispatcher,
    ReducingGuard,
    cancel,
    limit_entry,
    make_gate,
    own_id,
    reduce_close,
)
from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode, RefusalKind
from trader_safebox.gate.clock import ClockError, ExchangeClocks
from trader_safebox.gate.conn import decode_write, encode_reply
from trader_safebox.gate.journal import Journal, StatusKind, WriteKey, WriteState
from trader_safebox.gate.server import (
    RESPONSE_BODY_CAP_BYTES,
    Delivered,
    GateWriteAbortedError,
    OrderFacts,
    Undelivered,
)
from trader_safebox.wire import FaultPhase, GateEffect, GateOutcomeKind, NotReadyReason, Venue

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux journal (O_NOFOLLOW)")

GOLDEN = Path(__file__).resolve().parents[3] / "tests/fixtures/sbox_gate_write_v1.json"
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def numbered_id(number: int, role: str = "ent") -> str:
    digits = ""
    for _ in range(26):
        number, rest = divmod(number, 32)
        digits = CROCKFORD[rest] + digits
    return f"{role}L01{digits}"


def rows(directory: Path) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for path in sorted(directory.iterdir()):
        found.extend(json.loads(line) for line in path.read_bytes().splitlines())
    return found


def states(directory: Path) -> list[object]:
    return [row["row"]["state"] for row in rows(directory)]  # type: ignore[index]


def refusal(outcome: wire.GateOutcome) -> tuple[GuardCode, RefusalKind, int | None]:
    assert outcome.outcome is GateOutcomeKind.REFUSED
    assert outcome.refusal is not None
    return outcome.refusal.code, outcome.refusal.kind, outcome.refusal.retry_after_ms


def replaced(request: wire.WriteRequest, **changes: object) -> wire.WriteRequest:
    fields = {name: getattr(request, name) for name in request.__dataclass_fields__}
    fields.update(changes)
    return wire.WriteRequest(**fields)


class View:
    def __init__(self, facts: dict[str, OrderFacts]) -> None:
        self.facts = facts

    def order(self, key: WriteKey) -> OrderFacts | None:
        return self.facts.get(key.client_id)


class IncreasingGuard:
    """A test guard (SI6 stand-in) that passes a request as risk-increasing."""

    def decide(
        self,
        request: wire.WriteRequest,  # noqa: ARG002
        canonical: venues.CanonicalRequest,  # noqa: ARG002
    ) -> tuple[GateEffect, GuardCode | None]:
        return GateEffect.RISK_INCREASING, None


def test_the_shared_golden_is_refused_allowlist_with_the_golden_reply(tmp_path: Path) -> None:
    document = json.loads(GOLDEN.read_text(encoding="utf-8"))
    body = json.dumps(document["request_outer"], sort_keys=True, separators=(",", ":")).encode()
    gate = make_gate(tmp_path)
    outcome = gate.pipeline.handle(decode_write(body), role="core")
    expected = json.dumps(document["reply_outer"], sort_keys=True, separators=(",", ":")).encode()
    assert encode_reply(outcome) == len(expected).to_bytes(4, "big") + expected
    assert gate.dispatcher.sent == []
    assert rows(tmp_path) == []


@pytest.mark.parametrize("role", ["portal", "sictl", "deploy", "root", ""])
def test_only_core_writes(tmp_path: Path, role: str) -> None:
    gate = make_gate(tmp_path)
    assert refusal(gate.pipeline.handle(reduce_close(), role=role))[0] is GuardCode.ALLOWLIST
    assert gate.dispatcher.sent == []


def test_client_ids_must_be_own_without_a_guard_role_and_match_the_row(tmp_path: Path) -> None:
    gate = make_gate(tmp_path, guard=ReducingGuard())
    request = reduce_close()
    guard_role = own_id("gps")
    for changed in (
        replaced(request, client_id=own_id("cls", 2)),
        replaced(request, client_id="SYNTHETIC"),
        replaced(
            request,
            client_id=guard_role,
            params={**request.params, "newClientOrderId": guard_role},
        ),
    ):
        assert refusal(gate.pipeline.handle(changed, role="core")) == (
            GuardCode.ALLOWLIST,
            RefusalKind.CATEGORICAL,
            None,
        )
    assert gate.dispatcher.sent == []
    assert rows(tmp_path) == []


def test_the_stub_refuses_every_risk_increasing_request_with_zero_bytes(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    assert refusal(gate.pipeline.handle(limit_entry(), role="core")) == (
        GuardCode.LIVE_OFF,
        RefusalKind.RACE,
        None,
    )
    envelope = wire.GateEnvelope(
        origin=wire.GateOrigin.AI,
        effect=GateEffect.RISK_INCREASING,
        reference_symbol="BTCUSDT",
        authority_ref=None,
        authority_kind=None,
        declared_stop=None,
        worst_entry_price=None,
        target_leverage=None,
        margin_type=None,
        ceiling_set_sha256="0" * 64,
        guard_facts_sha256=None,
        facts_seq=None,
        mark_event_ms=None,
        bracket_sha256=None,
    )
    declared = replaced(reduce_close(), envelope=envelope)
    assert refusal(gate.pipeline.handle(declared, role="core"))[0] is GuardCode.LIVE_OFF
    assert refusal(gate.pipeline.handle(cancel(own_id("ent")), role="core"))[0] is (
        GuardCode.LIVE_OFF
    )
    assert gate.dispatcher.sent == []
    assert rows(tmp_path) == []


def test_no_signer_is_not_ready_key_missing_before_any_row(tmp_path: Path) -> None:
    gate = make_gate(tmp_path, dispatcher=RecordingDispatcher(is_ready=False))
    outcome = gate.pipeline.handle(reduce_close(), role="core")
    assert (outcome.outcome, outcome.not_ready) == (
        GateOutcomeKind.NOT_READY,
        NotReadyReason.KEY_MISSING,
    )
    assert gate.dispatcher.sent == []
    assert rows(tmp_path) == []


def test_a_reducing_close_is_journaled_then_signed_with_the_corrected_clock(tmp_path: Path) -> None:
    clock = FakeClock()
    dispatcher = RecordingDispatcher(
        answer=Delivered(
            200,
            {"X-MBX-USED-WEIGHT-1M": "12", "Set-Cookie": "opaque", "Retry-After": "\x00"},
            b'{"orderId":1}',
        )
    )
    gate = make_gate(tmp_path, clock=clock, dispatcher=dispatcher)
    request = reduce_close()
    outcome = gate.pipeline.handle(request, role="core")
    assert outcome.outcome is GateOutcomeKind.SENT
    assert outcome.sent is not None
    assert outcome.sent.body == '{"orderId":1}'
    assert dict(outcome.sent.rate_headers) == {"x-mbx-used-weight-1m": "12"}
    assert outcome.sent.sign_ts == clock.utc_ns // 1_000_000 + 250  # corrected, never the host
    ((venue, canonical, basis, protect),) = dispatcher.sent
    assert (venue, canonical.row_id, basis, protect) == (
        Venue.BINANCE,
        "BN-UM-ORDER-NEW",
        outcome.sent.sign_ts,
        True,
    )
    assert states(tmp_path) == ["INTENT", "SENT"]  # the row before the send, then its outcome
    status = gate.journal.status(request.client_id, BOOT_A)
    assert (status.kind, status.status, status.body) == (StatusKind.SENT, 200, '{"orderId":1}')


def test_an_unknown_clock_holds_a_reducing_close_probes_once_and_signs(tmp_path: Path) -> None:
    clock = FakeClock()
    probes: list[Venue] = []

    def probe(venue: Venue) -> None:
        probes.append(venue)
        clocks.add_sample(
            venue,
            server_ms=clock.utc_ns // 1_000_000 + 7,
            sent_utc_ns=clock.utc_ns,
            received_utc_ns=clock.utc_ns,
            sent_mono_ns=clock.mono_ns,
            received_mono_ns=clock.mono_ns,
        )

    clocks = ExchangeClocks(clock, probe)
    gate = make_gate(tmp_path, clock=clock, clocks=clocks)
    outcome = gate.pipeline.handle(reduce_close(), role="core")
    assert outcome.outcome is GateOutcomeKind.SENT
    assert probes == [Venue.BINANCE]
    assert states(tmp_path) == ["WAITING_CLOCK", "SENT"]


def test_unknown_clock_answers_not_ready_clock_never_a_guard_refusal(tmp_path: Path) -> None:
    clock = FakeClock(step_ns=3_000_000_000)
    held = make_gate(
        tmp_path / "held", clock=clock, clocks=ExchangeClocks(clock, lambda _venue: None)
    )
    outcome = held.pipeline.handle(reduce_close(), role="core")
    assert (outcome.outcome, outcome.not_ready) == (GateOutcomeKind.NOT_READY, NotReadyReason.CLOCK)
    assert held.dispatcher.sent == []
    assert states(tmp_path / "held") == ["WAITING_CLOCK", "NOT_SENT"]
    plain = FakeClock()
    increasing = make_gate(
        tmp_path / "ri",
        clock=plain,
        guard=IncreasingGuard(),
        clocks=ExchangeClocks(plain, lambda _venue: None),
    )
    outcome = increasing.pipeline.handle(limit_entry(), role="core")
    assert (outcome.outcome, outcome.not_ready) == (GateOutcomeKind.NOT_READY, NotReadyReason.CLOCK)
    assert increasing.dispatcher.sent == []
    assert rows(tmp_path / "ri") == []  # no hold, no row: nothing was signed


@pytest.mark.parametrize(
    ("phase", "state", "status"),
    [
        (FaultPhase.CONNECT, "NOT_SENT", StatusKind.NEVER_SENT),
        (FaultPhase.WRITE, "FAULT", StatusKind.UNKNOWN),
        (FaultPhase.READ, "FAULT", StatusKind.UNKNOWN),
    ],
)
def test_outcome_phases_connect_is_not_sent_write_and_read_are_faults(
    tmp_path: Path, phase: FaultPhase, state: str, status: StatusKind
) -> None:
    gate = make_gate(tmp_path, dispatcher=RecordingDispatcher(answer=Undelivered(phase)))
    request = reduce_close()
    outcome = gate.pipeline.handle(request, role="core")
    assert (outcome.outcome, outcome.fault_phase) == (GateOutcomeKind.FAULT, phase)
    assert len(gate.dispatcher.sent) == 1  # no automatic retry
    assert states(tmp_path) == ["INTENT", state]
    assert gate.journal.status(request.client_id, BOOT_A).kind is status


@pytest.mark.parametrize("body", [b"x" * (RESPONSE_BODY_CAP_BYTES + 1), b"\xff"])
def test_a_body_over_the_cap_or_not_utf8_is_a_read_fault(tmp_path: Path, body: bytes) -> None:
    gate = make_gate(tmp_path, dispatcher=RecordingDispatcher(answer=Delivered(200, {}, body)))
    outcome = gate.pipeline.handle(reduce_close(), role="core")
    assert (outcome.outcome, outcome.fault_phase) == (GateOutcomeKind.FAULT, FaultPhase.READ)
    assert states(tmp_path) == ["INTENT", "FAULT"]


def test_a_429_answer_pauses_cores_weight_bearing_lanes(tmp_path: Path) -> None:
    gate = make_gate(
        tmp_path, dispatcher=RecordingDispatcher(answer=Delivered(429, {"Retry-After": "3"}, b"{}"))
    )
    first = gate.pipeline.handle(reduce_close(own_id("cls", 1)), role="core")
    assert first.outcome is GateOutcomeKind.SENT
    assert "HOLD_429" in gate.events.kinds()
    coin = gate.pipeline.handle(reduce_close(own_id("cls", 2), segment="COIN_M"), role="core")
    assert refusal(coin)[0] is GuardCode.WEIGHT  # dapi weight 1, in the one Binance pool
    zero = gate.pipeline.handle(reduce_close(own_id("cls", 3)), role="core")
    assert zero.outcome is GateOutcomeKind.SENT  # weight-0 reduce-only placements continue


def test_an_offset_lost_after_the_row_is_not_ready_clock_and_not_sent(tmp_path: Path) -> None:
    class Racing(ExchangeClocks):
        def sign_basis_ms(self, venue: Venue) -> int:  # noqa: ARG002
            raise ClockError("clock offset unknown")

    clock = FakeClock()
    racing = Racing(clock, lambda _venue: None)
    for venue in Venue:
        racing.add_sample(
            venue,
            server_ms=clock.utc_ns // 1_000_000,
            sent_utc_ns=clock.utc_ns,
            received_utc_ns=clock.utc_ns,
            sent_mono_ns=clock.mono_ns,
            received_mono_ns=clock.mono_ns,
        )
    gate = make_gate(tmp_path, clock=clock, clocks=racing)
    request = reduce_close()
    outcome = gate.pipeline.handle(request, role="core")
    assert (outcome.outcome, outcome.not_ready) == (GateOutcomeKind.NOT_READY, NotReadyReason.CLOCK)
    assert gate.dispatcher.sent == []
    assert states(tmp_path) == ["INTENT", "NOT_SENT"]
    assert gate.journal.status(request.client_id, BOOT_A).kind is StatusKind.NEVER_SENT


def test_journal_failure_aborts_before_anything_is_signed(tmp_path: Path) -> None:
    class Broken(Journal):
        def record(self, *_args: object, **_kwargs: object) -> None:
            raise OSError(5, "EIO")

    gate = make_gate(tmp_path / "gate")
    (tmp_path / "broken").mkdir()
    gate.pipeline._journal = Broken(tmp_path / "broken", boot_id=BOOT_A, clock=gate.clock)
    with pytest.raises(GateWriteAbortedError):
        gate.pipeline.handle(reduce_close(), role="core")
    assert gate.dispatcher.sent == []
    assert "JOURNAL_FAILED" in gate.events.kinds()


def test_cancel_unknown_terminal_rate_and_unknown_outcomes(tmp_path: Path) -> None:
    placed, filled, unclear, never, resting = (own_id("ent", n) for n in range(1, 6))
    view = View(
        {
            filled: OrderFacts("FILLED", risk_increasing_entry=True),
            unclear: OrderFacts("FILLED", risk_increasing_entry=True),
            resting: OrderFacts("NEW", risk_increasing_entry=True),
        }
    )
    gate = make_gate(tmp_path, guard=ReducingGuard(), view=view)
    for cid, state in (
        (placed, WriteState.SENT),
        (filled, WriteState.SENT),
        (unclear, WriteState.INTENT),
    ):
        gate.journal.record(WriteKey("BINANCE", "USD_M", "BTCUSDT", cid), "p", state, cancel=False)
    assert refusal(gate.pipeline.handle(cancel(never), role="core")) == (
        GuardCode.CANCEL_UNKNOWN,
        RefusalKind.CATEGORICAL,
        None,
    )
    assert refusal(gate.pipeline.handle(cancel(filled), role="core"))[:2] == (
        GuardCode.CANCEL_TERMINAL,
        RefusalKind.RACE,
    )
    # Never CANCEL_TERMINAL while the id's outcome is UNKNOWN; a resting id is shown open.
    assert gate.pipeline.handle(cancel(unclear), role="core").outcome is GateOutcomeKind.SENT
    assert gate.pipeline.handle(cancel(resting), role="core").outcome is GateOutcomeKind.SENT
    sent = len(gate.dispatcher.sent)
    for _ in range(3):
        assert gate.pipeline.handle(cancel(placed), role="core").outcome is GateOutcomeKind.SENT
    assert refusal(gate.pipeline.handle(cancel(placed), role="core"))[0] is GuardCode.RATE
    assert len(gate.dispatcher.sent) == sent + 3


def test_terminal_cancel_loops_cost_nothing_and_core_reduce_caps_fapi_plus_dapi(
    tmp_path: Path,
) -> None:
    facts: dict[str, OrderFacts] = {}
    gate = make_gate(tmp_path, guard=ReducingGuard(), view=View(facts))
    targets: list[tuple[str, str]] = []
    for number in range(1_000):
        cid = numbered_id(number)
        segment = "USD_M" if number % 2 else "COIN_M"
        symbol = "BTCUSDT" if segment == "USD_M" else "BTCUSD_PERP"
        gate.journal.record(
            WriteKey("BINANCE", segment, symbol, cid), "p", WriteState.SENT, cancel=False
        )
        facts[cid] = OrderFacts("CANCELED", risk_increasing_entry=False)
        targets.append((cid, segment))
    for cid, segment in targets:
        assert refusal(gate.pipeline.handle(cancel(cid, segment=segment), role="core"))[0] is (
            GuardCode.CANCEL_TERMINAL
        )
    assert gate.dispatcher.sent == []
    now_ms = gate.clock.monotonic_ns() // 1_000_000
    use = gate.weights._use(Venue.BINANCE, now_ms)
    assert (use.used, use.core_reduce_used) == (0, 0)
    facts.clear()  # the same ids now unknown to the view but SENT by the journal: live
    admitted = 0
    for cid, segment in targets[:301]:
        outcome = gate.pipeline.handle(cancel(cid, segment=segment), role="core")
        if outcome.outcome is GateOutcomeKind.SENT:
            admitted += 1
        else:
            assert refusal(outcome)[0] is GuardCode.WEIGHT
    assert admitted == 300  # CORE_REDUCE's frozen 300 a minute, fapi and dapi as one pool
    use = gate.weights._use(Venue.BINANCE, now_ms)
    assert use.used <= 1_890
