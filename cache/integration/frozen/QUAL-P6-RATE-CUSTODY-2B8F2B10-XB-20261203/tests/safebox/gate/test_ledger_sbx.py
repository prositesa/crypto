"""The sbox.db ledger, SBOX_UNSTABLE, the start self-test and the sbx entry point (SI5)."""

import dataclasses
import json
import socket
import sqlite3
import sys
import tempfile
import threading
import uuid
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import (
    BOOT_A,
    FakeClock,
    RecordingDispatcher,
    known_clocks,
    limit_entry,
    own_id,
    reduce_close,
)
from tests.safebox.gate.test_server import peer, wait_until
from tests.safebox.gate.test_verbs import LooseMove, replace
from tests.safebox.gate.wirepeer import request_frame, write_frame
from trader_safebox import sbx, selftest, venues, wire
from trader_safebox.codes import GuardCode
from trader_safebox.gate import server as gate_server
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.server import ProtectError, UnreachableVenues
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind
from trader_safebox.wire import GateEffect, Venue

MINUTE = 60_000_000_000


def test_the_ledger_is_a_verified_hash_chain(tmp_path: Path) -> None:
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    assert ledger.record(LedgerKind.SECURITY_EVENT, {"uid": 1004, "count": 2}) == 1
    assert ledger.record("HOLD_429", {"venue": "BINANCE"}) == 2
    ledger.verify()
    with pytest.raises(LedgerError, match="kind"):
        ledger.record("FREE_TEXT", {})
    with pytest.raises(LedgerError, match="shape"):
        ledger.record(LedgerKind.HOLD_429, {"x": 1.5})  # type: ignore[dict-item]
    ledger.close()
    with sqlite3.connect(tmp_path / "sbox.db") as raw:
        raw.execute("UPDATE ledger SET fields = ? WHERE seq = 1", ('{"uid":1001}',))
    raw.close()
    with pytest.raises(LedgerError, match="broken"):
        Ledger(tmp_path / "sbox.db", clock=clock)


def test_two_unclean_exits_within_ten_minutes_latch_sbox_unstable(tmp_path: Path) -> None:
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    assert not ledger.start_run(boot_id=BOOT_A)
    ledger.stop_run(clean=True)
    assert not ledger.start_run(boot_id=BOOT_A)  # clean before
    clock.advance(MINUTE)
    assert not ledger.start_run(boot_id=BOOT_A)  # one unclean exit
    clock.advance(MINUTE)
    assert ledger.start_run(boot_id=BOOT_A)  # the second within 10 minutes
    assert [
        kind for kind in (LedgerKind.SBOX_UNSTABLE, LedgerKind.ROLLBACK_S1) if ledger.rows(kind)
    ]
    clock.advance(60 * MINUTE)
    assert not ledger.unstable()  # 1 h after the latch
    ledger.close()


def test_unclean_exits_further_apart_do_not_latch(tmp_path: Path) -> None:
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    ledger.start_run(boot_id=BOOT_A)
    clock.advance(MINUTE)
    ledger.start_run(boot_id=BOOT_A)
    clock.advance(11 * MINUTE)
    assert not ledger.start_run(boot_id=BOOT_A)
    assert ledger.rows(LedgerKind.SBOX_UNSTABLE) == []
    ledger.close()


@pytest.mark.skipif(sys.platform != "linux", reason="Linux /proc and O_NOFOLLOW")
def test_the_self_test_passes_on_the_image_and_reports_fixed_codes(tmp_path: Path) -> None:
    clock = FakeClock()
    report = selftest.run()
    assert (report.ok, report.failures, report.notices) == (True, (), ())
    journal_dir = tmp_path / "journal"
    journal_dir.mkdir()
    journal = Journal(journal_dir, boot_id=BOOT_A, clock=clock)
    journal.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", own_id()),
        "r",
        WriteState.INTENT,
        action=WriteAction.PLACE,
    )
    journal.close()
    (path,) = journal_dir.glob("*.jsonl")
    path.write_bytes(path.read_bytes() + b'{"half')
    report = selftest.run(journal_dir=journal_dir)
    assert (report.ok, report.notices) == (True, ("JOURNAL_TAIL_CUT",))  # a notice, not a failure
    path.write_bytes(b"garbage\n")
    assert selftest.run(journal_dir=journal_dir).failures == ("JOURNAL",)
    ledger_path = tmp_path / "sbox.db"
    ledger_path.write_bytes(b"not a database at all" * 100)
    assert selftest.run(ledger_path=ledger_path, clock=clock).failures == ("LEDGER",)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux /proc")
@pytest.mark.parametrize(
    ("check", "code"),
    [
        ("_matrix", "PEER_MATRIX"),
        ("_allowlist", "ALLOWLIST"),
        ("_ceilings", "CEILINGS"),
        ("_codec", "CODEC_KAT"),
        ("_descriptors", "FD_HEADROOM"),
    ],
)
def test_each_failed_check_names_its_fixed_code(
    check: str, code: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selftest, check, lambda: False)
    report = selftest.run()
    assert (report.ok, report.failures) == (False, (code,))


@pytest.mark.parametrize(
    "argv", [[], ["serve", "--state", "elsewhere"], ["bogus"], ["selftest", "x"]]
)
def test_the_command_line_is_closed(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert sbx.main(argv) == sbx.EXIT_USAGE
    assert "usage" in capsys.readouterr().err


@pytest.mark.skipif(sys.platform != "linux", reason="Linux sockets and /proc")
def test_serve_composes_listens_after_protect_and_stops_clean() -> None:
    root = Path(tempfile.mkdtemp(prefix="si5-sbx-"))
    (root / "state").mkdir()
    (root / "run").mkdir()
    layout = sbx.Layout(
        state=root / "state",
        local_run=root / "run",
        gate_address="\0si5-peer-" + uuid.uuid4().hex,
        root_address="\0si5-peer-" + uuid.uuid4().hex,
    )
    stop = threading.Event()
    clock = FakeClock()
    codes: list[int] = []
    runner = threading.Thread(
        target=lambda: codes.append(
            sbx.serve(layout, clock=clock, boot_id=BOOT_A, stop=stop, seams=sbx.default_seams())
        )
    )
    runner.start()
    status = layout.local_run / "status.json"
    waited = threading.Event()
    for _ in range(500):
        if status.exists():
            break
        waited.wait(0.01)
    assert json.loads(status.read_text(encoding="utf-8"))["word"] == "KEY_MISSING"
    assert oct(status.stat().st_mode & 0o777) == "0o644"
    stop.set()
    runner.join(10)
    assert codes == [sbx.EXIT_OK]
    ledger = Ledger(layout.state / "sbox.db", clock=clock)
    assert [len(ledger.rows(kind)) for kind in (LedgerKind.SBOX_START, LedgerKind.SBOX_STOP)] == [
        1,
        1,
    ]
    assert [fields for _, fields in ledger.rows(LedgerKind.SBOX_STOP)] == [{"clean": True}]
    ledger.close()
    assert (layout.state / "journal").is_dir()


class ByReduceOnly:
    """A guard (SI6 stand-in) admitting every order: reduce-only RISK_REDUCING, else increasing."""

    def decide(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]:
        del canonical
        if request.params.get("reduceOnly") == "true":
            return GateEffect.RISK_REDUCING, None
        return GateEffect.RISK_INCREASING, None


def latch_row(latch: GuardCode, clock: FakeClock) -> tuple[LedgerKind, dict[str, str | int]]:
    """The ledger row a former run left for ``latch`` (restored at start, never re-asked)."""
    if latch is GuardCode.HALT:
        return LedgerKind.HALT, {"actor": "HUMAN", "peer": "portal", "verb": "halt"}
    if latch is GuardCode.VENUE_STOPPED:
        return LedgerKind.VENUE_STOP, {
            "venue": "BINANCE", "actor": "HUMAN", "peer": "portal", "verb": "venue.stop",
        }  # fmt: skip
    return LedgerKind.SBOX_UNSTABLE, {"until_ns": clock.now_utc_ns() + 60 * MINUTE, "exits": 2}


@pytest.mark.skipif(sys.platform != "linux", reason="Linux sockets, uids and /proc")
@pytest.mark.parametrize("latch", [GuardCode.HALT, GuardCode.VENUE_STOPPED, GuardCode.LATCHED])
def test_serve_puts_every_latch_before_gate_write_and_gate_replace_stop(
    latch: GuardCode, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Core's risk-increasing gate.write and a loosening gate.replace_stop send zero bytes under
    a latch of the ledger; a reduce-only close behind them on the same connection is sent."""
    root = Path(tempfile.mkdtemp(prefix="si5-sbx-"))
    (root / "state").mkdir()
    (root / "run").mkdir()
    layout = sbx.Layout(
        state=root / "state",
        local_run=root / "run",
        gate_address="\0si5-peer-" + uuid.uuid4().hex,
        root_address="\0si5-peer-" + uuid.uuid4().hex,
    )
    clock = FakeClock()
    ledger = Ledger(layout.state / "sbox.db", clock=clock)
    ledger.record(*latch_row(latch, clock))
    ledger.close()

    def synced(_clock: object, _probe: object) -> ExchangeClocks:
        return known_clocks(clock)  # every offset known: only a latch can stop a send

    monkeypatch.setattr(sbx, "ExchangeClocks", synced)
    dispatcher = RecordingDispatcher()
    seams = dataclasses.replace(
        sbx.default_seams(), dispatcher=dispatcher, guard=ByReduceOnly(), move_guard=LooseMove()
    )
    stop = threading.Event()
    codes: list[int] = []
    runner = threading.Thread(
        target=lambda: codes.append(
            sbx.serve(layout, clock=clock, boot_id=BOOT_A, stop=stop, seams=seams)
        )
    )
    runner.start()
    close = reduce_close(own_id("cls", 1))
    frames = (
        write_frame(limit_entry())
        + request_frame("gate.replace_stop", replace(own_id("stp", 2), own_id("stp", 1)))
        + write_frame(close)
    )
    try:
        assert wait_until((layout.local_run / "status.json").exists)
        with peer(1001, layout.gate_address, frames):
            assert wait_until(lambda: len(dispatcher.sent) > 0)
    finally:
        stop.set()
        runner.join(10)
    assert codes == [sbx.EXIT_OK]
    sent = [(venue, request.query) for venue, request, _, _ in dispatcher.sent]
    assert len(sent) == 1, sent  # the close only: zero bytes for the entry and the move
    assert sent[0][0] is Venue.BINANCE
    assert sent[0][1].startswith("newClientOrderId=" + close.client_id)


class NoB2(UnreachableVenues):
    """A protect phase whose B2 step fails: every start exits by ProtectError."""

    def drawdown_b2(self) -> bool:
        return False


@pytest.mark.skipif(sys.platform != "linux", reason="Linux sockets and /proc")
def test_failed_b2_in_actual_serve_prevents_all_listener_binds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, run = tmp_path / "state", tmp_path / "run"
    state.mkdir()
    run.mkdir()
    layout = sbx.Layout(
        state=state,
        local_run=run,
        gate_address="\0si5-peer-" + uuid.uuid4().hex,
        root_address="\0si5-peer-" + uuid.uuid4().hex,
    )
    attempted: list[str] = []
    actual_bind = gate_server._bind

    def record_bind(address: str, mode: int | None) -> socket.socket:
        attempted.append(address)
        return actual_bind(address, mode)

    monkeypatch.setattr(gate_server, "_bind", record_bind)
    seams = dataclasses.replace(sbx.default_seams(), steps=NoB2())
    with pytest.raises(ProtectError, match="B2 has not run"):
        sbx.serve(layout, clock=FakeClock(), boot_id=BOOT_A, stop=threading.Event(), seams=seams)
    assert attempted == []
    assert not (run / "status.json").exists()


@pytest.mark.skipif(sys.platform != "linux", reason="Linux sockets and /proc")
def test_exception_exits_are_unclean_and_two_within_ten_minutes_latch() -> None:
    root = Path(tempfile.mkdtemp(prefix="si5-sbx-"))
    (root / "state").mkdir()
    (root / "run").mkdir()
    layout = sbx.Layout(
        state=root / "state",
        local_run=root / "run",
        gate_address="\0si5-peer-" + uuid.uuid4().hex,
        root_address="\0si5-peer-" + uuid.uuid4().hex,
    )
    clock = FakeClock()
    seams = dataclasses.replace(sbx.default_seams(), steps=NoB2())
    latched: list[bool] = []
    for _ in range(3):
        with pytest.raises(ProtectError):
            sbx.serve(layout, clock=clock, boot_id=BOOT_A, stop=threading.Event(), seams=seams)
        ledger = Ledger(layout.state / "sbox.db", clock=clock)
        latched.append(ledger.unstable())
        ledger.close()
        clock.advance(MINUTE)
    assert latched == [False, False, True]  # the third start follows two unclean exits
    ledger = Ledger(layout.state / "sbox.db", clock=clock)
    assert [fields for _, fields in ledger.rows(LedgerKind.SBOX_STOP)] == [{"clean": False}] * 3
    assert len(ledger.rows(LedgerKind.SBOX_UNSTABLE)) == 1
    assert ledger.rows(LedgerKind.ROLLBACK_S1) != []
    ledger.close()


def test_a_clean_stop_between_unclean_exits_resets_the_run(tmp_path: Path) -> None:
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    ledger.start_run(boot_id=BOOT_A)
    ledger.stop_run(clean=False)
    clock.advance(MINUTE)
    assert not ledger.start_run(boot_id=BOOT_A)  # one unclean exit
    ledger.stop_run(clean=True)
    clock.advance(MINUTE)
    assert not ledger.start_run(boot_id=BOOT_A)  # the last exit was clean
    ledger.stop_run(clean=False)
    clock.advance(MINUTE)
    assert ledger.start_run(boot_id=BOOT_A)  # two unclean exits within 10 minutes
    ledger.close()


@pytest.mark.skipif(sys.platform != "linux", reason="Linux /proc")
def test_serve_refuses_to_start_when_the_self_test_fails() -> None:
    root = Path(tempfile.mkdtemp(prefix="si5-sbx-"))
    (root / "state" / "journal").mkdir(parents=True)
    (root / "state" / "journal" / "notes.txt").write_text("x", encoding="utf-8")
    layout = sbx.Layout(
        state=root / "state",
        local_run=root,
        gate_address="\0si5-peer-" + uuid.uuid4().hex,
        root_address="\0si5-peer-" + uuid.uuid4().hex,
    )
    code = sbx.serve(
        layout, clock=FakeClock(), boot_id=BOOT_A, stop=threading.Event(), seams=sbx.default_seams()
    )
    assert code == sbx.EXIT_FAILED
    assert not (layout.state / "sbox.db").exists()
