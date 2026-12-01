"""P5 H2 AMENDMENT 5: CP-SBX, CP-PWR and write.status UNKNOWN across a boot-id change.

Owner document: .cache/p5-design/PLAN.md task H2 and AMENDMENT 5 ("H2 adds CP-SBX, CP-PWR and
write.status UNKNOWN across a boot-id change"; E11 "CP-SBX (sbox killed after the send and
before the reply)"; E19 "CP-PWR host power cut within 1 s after the send"; E13 "before deciding
D14, Recon calls write.status for every gps, gfl or gfd cid that has no journal row"; "a
guard-role cid that sbox reports as NEVER_SENT or UNKNOWN, or that cannot be checked, stays under
D14 (fail closed)") and .cache/si-design/PLAN.md 4.4 and PLAT-13 (write.status answers
NEVER_SENT only when the asking boot id equals the current kernel boot id). Written by a
non-author of the code under test.

Through the safe-box gate: the REAL sbox gate journal (trader_safebox.gate.journal.Journal, on
a temporary directory) is written up to the crash point, the sbox process dies, the host may
reboot (a new kernel boot id), the journal is opened again (an unsynced tail is cut), and its
write.status answers feed the REAL Recon's GuardSentStatus port over the E13 rig. A guard-minted
order (gps) of ours works at the venue with no core journal row:

* SENT (the closing row was synced): the order is the guard's backstop, adopted (ADOPT_ORDER),
  no D14 trip;
* CP-SBX (sbox killed after the send, before the reply: only the INTENT row): UNKNOWN on any
  boot; D14 trips and the order is adopted (ADOPT_ORDER), never cancelled;
* CP-PWR (the power failed before the SENT row reached the disk: the torn tail is cut at the
  next start, on a new boot): UNKNOWN; D14 trips;
* the whole placement lost: UNKNOWN across the boot-id change (never NEVER_SENT); on the same
  boot NEVER_SENT; D14 trips either way.

CP-SBX on core's own write path (the real ExecEngine and the real FULL Store): the gate's
reply is lost after the venue executed; core reports UNKNOWN_OUTCOME and keeps the row SENT; a
host reboot follows; the new instance reports it UNKNOWN_OUTCOME again and nothing is sent
again. Not shown here (reported UNCOVERED): a write.status answer or a venue query for core's
own client ids consumed by a product component (no production consumer exists), and a real
sbox process killed under core's SignedVenueClient.

The GateSentStatus bridge below is this test's own adapter: no production GuardSentStatus
adapter exists yet (only the Protocol in trader/recon/recon.py), so how write.status is asked
(here with the boot id BOOT_A of the send for a guard cid that has no core row) is an
assumption of this test, reported UNCOVERED.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from tests.hardening.h2.test_kill_loop import SERIAL_BASE, key_of, posts, store
from tests.safebox.gate.fakes import BOOT_A, BOOT_B, FakeClock
from tests.unit.execution.e11_support import SimRig, sim_clock, sim_entry, sim_venue
from tests.unit.recon.e13_support import ReconRig, not_match, recon_rig, resting_entry
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.execution.engine import ExecStatus
from trader.recon.recon import ReconPass
from trader_domain.exec_ids import ClientIdRole
from trader_domain.recon_model import ClientBinding, DriftRule, ReconKind, RepairKind
from trader_domain.risk_codes import RiskCode
from trader_safebox.gate.journal import Journal, StatusKind, WriteAction, WriteKey, WriteState

NS: Final = 1_000_000_000
GUARD_CID: Final = "gpsS01" + "7" * 26
"""A guard-minted protective stop id (gps, SIMULATION letter): sbox mints it, core never can."""
TORN_BYTES: Final = 40


@dataclass
class GateSentStatus:
    """Recon's GuardSentStatus over the real sbox gate journal: write.status of a guard cid,
    asked with the boot id of the send (True SENT, False NEVER_SENT, None UNKNOWN)."""

    status: Callable[[str, str], StatusKind]
    tx2_boot_id: str
    asked: list[str] = field(default_factory=list)

    async def sent(self, binding: ClientBinding) -> bool | None:
        self.asked.append(binding.client_id)
        kind = self.status(binding.client_id, self.tx2_boot_id)
        return {StatusKind.SENT: True, StatusKind.NEVER_SENT: False}.get(kind)


def guard_order_rig() -> ReconRig:
    """The E13 rig plus a guard-minted working order of ours with no core journal row."""
    rig = recon_rig(protect=True)
    request = resting_entry(rig.venue, serial=7, price="80000.00")
    rows = asyncio.run(rig.venue.working_orders(rig.key, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    (native,) = (row for row in rows.snapshot if row.client_id == request.client_id)
    reader = rig.reader()
    reader.hidden = {request.client_id}
    reader.extra_orders = [
        native.model_copy(update={"client_id": GUARD_CID, "order_id": "GUARD-1"})
    ]
    return rig


def judged(status: Callable[[str, str], StatusKind]) -> tuple[ReconPass, GateSentStatus]:
    """One boot FULL read of the guard-order rig, write.status answered by ``status``."""
    rig = guard_order_rig()
    port = GateSentStatus(status, BOOT_A)
    rig.recon._sent_status = port
    result = rig.full(boot=True, execute=False)
    return result, port


def guard_verdicts(result: ReconPass) -> list[tuple[ReconKind, str]]:
    return [
        (v.kind, v.table_row)
        for v in result.verdicts.verdicts
        if v.rule is DriftRule.D14 and v.client_id == GUARD_CID
    ]


def guard_actions(result: ReconPass) -> set[RepairKind]:
    """The repair kinds proposed for the guard order (its venue id GUARD-1)."""
    return {a.kind for a in result.verdicts.actions if a.target_id == "GUARD-1"}


def check_d14_trips_unless_the_gate_proves_sent(status: Callable[[str, str], StatusKind]) -> None:
    """Fail closed: any answer but SENT keeps the guard cid under D14; never cancelled."""
    result, port = judged(status)
    assert port.asked == [GUARD_CID]
    assert result.durability_violation, not_match(result)
    assert guard_verdicts(result) == [(ReconKind.MISMATCH, "RC-O02")]
    assert RiskCode.EXCHANGE_INCONSISTENT in result.verdicts.ntc
    actions = guard_actions(result)
    assert RepairKind.ADOPT_ORDER in actions, actions  # adopted
    assert RepairKind.CANCEL_BY_ID not in actions  # never cancelled


def check_sent_guard_order_is_the_backstop(status: Callable[[str, str], StatusKind]) -> None:
    result, port = judged(status)
    assert port.asked == [GUARD_CID]
    assert not result.durability_violation, not_match(result)
    assert guard_verdicts(result) == [(ReconKind.MATCH, "AMEND5:SENT-guard")]
    assert RiskCode.GUARD_BACKSTOP in result.verdicts.ntc
    actions = guard_actions(result)
    assert RepairKind.ADOPT_ORDER in actions, actions  # the guard's backstop is adopted
    assert RepairKind.CANCEL_BY_ID not in actions


# --- the real gate journal across the crash points --------------------------------------------


def _key() -> WriteKey:
    return WriteKey("BINANCE", "USD_M", "BTCUSDT", GUARD_CID)


def _day_file(directory: Path) -> Path:
    (path,) = sorted(directory.glob("*.jsonl"))
    return path


def gate_after(directory: Path, crash: str, *, reboot: bool = True) -> Journal:
    """The sbox gate journal written up to ``crash``, then sbox (and the host) restarted."""
    directory.mkdir(parents=True, exist_ok=True)
    clock = FakeClock()
    first = Journal(directory, boot_id=BOOT_A, clock=clock)
    if crash == "sent":
        first.record(_key(), "g1", WriteState.INTENT, action=WriteAction.PLACE)
        first.record(_key(), "g1", WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}")
        first.sync()
    elif crash == "cp_sbx":
        first.record(_key(), "g1", WriteState.INTENT, action=WriteAction.PLACE)
        first.sync()
    elif crash == "cp_pwr":
        first.record(_key(), "g1", WriteState.INTENT, action=WriteAction.PLACE)
        first.sync()
        synced = _day_file(directory).stat().st_size
        first.record(_key(), "g1", WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}")
        first.close()
        path = _day_file(directory)
        whole = path.read_bytes()
        path.write_bytes(whole[: synced + TORN_BYTES])  # the last fdatasync plus a torn half
        return Journal(directory, boot_id=BOOT_B if reboot else BOOT_A, clock=clock)
    elif crash != "lost":
        raise ValueError(crash)
    first.close()
    return Journal(directory, boot_id=BOOT_B if reboot else BOOT_A, clock=clock)


def status_of(journal: Journal) -> Callable[[str, str], StatusKind]:
    """The gate journal's write.status answer kind, as the GuardSentStatus port reads it."""

    def answer(client_id: str, tx2_boot_id: str) -> StatusKind:
        return journal.status(client_id, tx2_boot_id).kind

    return answer


def check_gate_journal_answers(directory: Path) -> None:
    """write.status across the boot-id change, through the real gate journal."""
    expected = {
        ("sent", True): StatusKind.SENT,
        ("cp_sbx", True): StatusKind.UNKNOWN,
        ("cp_pwr", True): StatusKind.UNKNOWN,
        ("lost", True): StatusKind.UNKNOWN,
        ("lost", False): StatusKind.NEVER_SENT,
    }
    for (crash, reboot), kind in expected.items():
        journal = gate_after(directory / f"{crash}-{reboot}", crash, reboot=reboot)
        try:
            if crash == "cp_pwr":
                assert journal.tail_cut is not None
            assert journal.status(GUARD_CID, BOOT_A).kind is kind, (crash, reboot)
            answers = status_of(journal)
            if kind is StatusKind.SENT:
                check_sent_guard_order_is_the_backstop(answers)
            else:
                check_d14_trips_unless_the_gate_proves_sent(answers)
        finally:
            journal.close()


def test_write_status_unknown_across_a_boot_change_keeps_the_guard_order_under_d14(
    tmp_path: Path,
) -> None:
    assert ClientIdRole(GUARD_CID[:3]) is ClientIdRole.GPS
    check_gate_journal_answers(tmp_path)


def fixed(kind: StatusKind) -> Callable[[str, str], StatusKind]:
    """A write.status that always answers ``kind`` (the port's contract, without the journal)."""

    def answer(client_id: str, tx2_boot_id: str) -> StatusKind:
        del client_id, tx2_boot_id
        return kind

    return answer


def test_recon_binds_a_guard_order_only_on_a_sent_answer() -> None:
    check_sent_guard_order_is_the_backstop(fixed(StatusKind.SENT))
    for kind in (StatusKind.UNKNOWN, StatusKind.NEVER_SENT):
        check_d14_trips_unless_the_gate_proves_sent(fixed(kind))


# --- CP-SBX on core's own write path -----------------------------------------------------------


def check_cp_sbx_on_the_core_path(directory: Path) -> None:
    world = sim_clock()
    venue = sim_venue(world, liquid=True)
    venue.faults = FaultScript((Fault(FaultKind.WRITE_UNKNOWN, "submit_order", 0, None),))
    serial = SERIAL_BASE + 900
    intent = sim_entry(serial)[0]
    key = key_of(serial)
    with store(directory, world) as first:
        rig = SimRig(world, venue, first.journal, WRITE_TABLE)
        report = rig.submit(rig.engine(), intent)  # sbox died after the send, reply lost
        record = first.journal.record(key)
        assert record is not None
        cid = record.client_id
        assert cid is not None
        assert (report.status, report.client_id) == (ExecStatus.UNKNOWN_OUTCOME, cid)
        assert first.journal.dispatch_state(key) == "SENT"
        assert [call.executed for call in venue.log] == [True]
    world.advance_ns(5 * 60 * NS)  # the host reboots
    with store(directory, world) as second:
        reborn = SimRig(world, venue, second.journal, WRITE_TABLE, boots=rig.boots)
        engine = reborn.engine(reboot=True)
        resumed = asyncio.run(engine.resume())
        assert [(item.status, item.client_id) for item in resumed] == [
            (ExecStatus.UNKNOWN_OUTCOME, cid)
        ]
        repeat = reborn.submit(engine, intent)
        assert (repeat.status, repeat.code) == (ExecStatus.DUPLICATE, RiskCode.DUPLICATE_INTENT)
        assert posts(venue) == [cid]  # nothing sent again
        assert second.journal.dispatch_state(key) == "SENT"  # never NOT_SENT


def test_cp_sbx_on_the_core_path_is_unknown_and_never_resent_over_a_reboot(
    tmp_path: Path,
) -> None:
    check_cp_sbx_on_the_core_path(tmp_path)
