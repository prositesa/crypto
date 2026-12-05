"""P5 H2 mutations: each recovery guard, broken in memory, is caught by its H2 check.

Owner document: .cache/p5-design/PLAN.md task H2 ("at least 8 new mutations") and H5 (every
H1-H4 mutation listed with its killing test). Written by a non-author of the code under test.

Every mutation recompiles ONE real product function or method from its source text with one
textual change (tests/hardening/h2/mutants.py; a missing anchor is MutantNotAppliedError, never
a pass) and installs it for that test only; nothing on disk changes. The H2 check of the guarded
behaviour must then FAIL. Where a check is cheap, the test first shows it passing on the real
product.

Mutations (ids for the H5 table; the killing check in brackets):
    H2-M01 ExecEngine.resume forgets a SENT row (no UNKNOWN_OUTCOME for it) [kill loop]
    H2-M02 BootClockGate.state ignores the persisted wall-clock mark (K1) [power cut]
    H2-M03 Recon._run_pass reads during a 418 ban [418 at boot]
    H2-M04 RecoverySequence.retry_restore takes the day from the host clock (K3) [midnight]
    H2-M05 day_start_equity drops an income row booked at exactly 00:00 [midnight]
    H2-M06 _compare_ownership judges an orphan of ours MATCH (D14 silenced) [lying flush]
    H2-M07 Recon._sent_bindings binds a guard cid that write.status calls UNKNOWN [gate]
    H2-M08 gate Journal.status answers NEVER_SENT across a boot-id change [gate journal]
    H2-M09 EmergencyJournal._reload opens over a torn tail [EJ physical reopen]
    H2-M10 ej_chain_verify calls a torn final row a chain break [EJ every prefix]
    H2-M11 WriterInstanceLock creates core.db when it is absent [emergency mode]
    H2-M12 GapReplayCore._replay_bar drops the funding print of its bar (00:00) [PAPER]

Three first designs were stopped by a deeper product guard before the H2 check could judge them
(defence in depth, recorded for H5): resume settling a SENT row never-sent stops at
EXEC_CREATED_ORDER_REQUIRED; a PAPER replay before the processed cut stops at the snapshot
restore ("restoration cannot move the engine chronology backwards"); and a funding print
supplied twice is still refused by VenueCore.funding ("cannot be booked twice").
"""

from pathlib import Path

import pytest

from tests.hardening.h2 import (
    test_ejournal_tail,
    test_emergency_store,
    test_kill_loop,
    test_lying_flush,
    test_paper_gap,
    test_power_cut,
    test_safebox_boot,
)
from tests.hardening.h2.mutants import (
    MutantNotAppliedError,
    assert_bites,
    install,
    mutant,
)
from tests.unit.execution.test_ejournal import private_directory
from trader.execution.ejournal import EmergencyJournal
from trader.execution.engine import ExecEngine
from trader.recon import recovery
from trader.recon.recon import Recon
from trader.recon.recovery import BootClockGate, RecoverySequence
from trader.sys.service.emergency_entry import WriterInstanceLock
from trader_domain import exec_journal, recon_model
from trader_domain.venue_gap import GapReplayCore
from trader_safebox.gate.journal import Journal, StatusKind

SHORT_LOOP = 12
"""Two full rounds of the six crash points: enough for every row state to occur."""


def test_a_missing_anchor_never_passes_for_a_bite() -> None:
    with pytest.raises(MutantNotAppliedError):
        mutant(ExecEngine, "resume", "no such text in resume", "x")
    with pytest.raises(MutantNotAppliedError):
        mutant(recovery, "day_start_equity", "midnight", "x")  # ambiguous: more than once


def test_h2_m01_resume_settling_a_sent_row_never_sent_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_kill_loop.check_kill_loop(cycles=SHORT_LOOP)
    install(monkeypatch, ExecEngine, "_resume", 'elif state == "SENT":', 'elif state == "LOST":')
    assert_bites(lambda: test_kill_loop.check_kill_loop(cycles=SHORT_LOOP))


def test_h2_m02_a_boot_clock_gate_without_the_wall_mark_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(
        monkeypatch,
        BootClockGate,
        "state",
        "if self._mark is not None and self._clock.now_utc_ns() < self._mark:",
        "if False:",
    )
    assert_bites(test_power_cut.check_power_cut_recovery)


def test_h2_m03_reading_during_a_418_ban_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    test_power_cut.check_ban_at_boot()
    # The ban guard opens the pass body, which the Recon H4-D6 fix (PLAN 7.3 UNKNOWN, M66) moved
    # from _run into _run_pass; _run now only wraps it to reset the stable count on a raise.
    install(
        monkeypatch,
        Recon,
        "_run_pass",
        "if self._rate is not None and self._rate.banned():",
        "if False:",
    )
    assert_bites(test_power_cut.check_ban_at_boot)


def test_h2_m04_the_day_from_the_host_clock_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    install(
        monkeypatch,
        RecoverySequence,
        "retry_restore",
        "now = self._ports.corrected_utc_ns()",
        "now = self._ports.clock.now_utc_ns()",
    )
    assert_bites(test_power_cut.check_midnight_outage)


def test_h2_m05_a_loss_at_exactly_midnight_dropped_from_today_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(
        monkeypatch,
        recovery,
        "day_start_equity",
        "if _income_ns(row) >= midnight]",
        "if _income_ns(row) > midnight]",
    )
    assert_bites(test_power_cut.check_midnight_outage)


def test_h2_m06_a_silenced_durability_sentinel_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(
        monkeypatch,
        recon_model,
        "_compare_ownership",
        'ReconKind.MISMATCH,\n                "RC-O02",',
        'ReconKind.MATCH,\n                "RC-O02",',
    )
    assert_bites(test_lying_flush.check_lying_flush_trips_the_sentinel)


def test_h2_m07_a_guard_order_bound_on_an_unknown_write_status_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unknown(_cid: str, _boot: str) -> StatusKind:
        return StatusKind.UNKNOWN

    test_safebox_boot.check_d14_trips_unless_the_gate_proves_sent(unknown)
    install(
        monkeypatch,
        Recon,
        "_sent_bindings",
        "if await self._sent_status.sent(binding) is True:",
        "if await self._sent_status.sent(binding) is not False:",
    )
    assert_bites(lambda: test_safebox_boot.check_d14_trips_unless_the_gate_proves_sent(unknown))


def test_h2_m08_never_sent_across_a_boot_change_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install(
        monkeypatch,
        Journal,
        "status",
        "return StatusAnswer(StatusKind.NEVER_SENT if same_boot else StatusKind.UNKNOWN)",
        "return StatusAnswer(StatusKind.NEVER_SENT)",
    )
    assert_bites(lambda: test_safebox_boot.check_gate_journal_answers(tmp_path))


# Since H2-D1 the reopen refuses a torn tail through two conditions: ej_chain_verify's torn_tail and
# the unterminated final row. Every cut of the physical-reopen check trips both, so removing either
# one alone is an equivalent mutant (measured on the router 2026-11-07, three-mutant probe
# m09probe2-arm). M09 therefore removes the whole torn-tail refusal: both conditions at once.
_TORN_TAIL_REFUSAL = (
    "if not checked.verified or checked.torn_tail:\n"
    '        raise SinkFailureError("JOURNAL_REPLAY_REQUIRED")\n'
    '    end = data.find(b"\\x00")\n'
    "    end = len(data) if end < 0 else end\n"
    '    if end and data[end - 1 : end] != b"\\n":'
)
_TORN_TAIL_REFUSAL_REMOVED = (
    "if not checked.verified:\n"
    '        raise SinkFailureError("JOURNAL_REPLAY_REQUIRED")\n'
    '    end = data.find(b"\\x00")\n'
    "    end = len(data) if end < 0 else end\n"
    "    if False:"
)


def test_h2_m09_an_emergency_journal_opened_over_a_torn_tail_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    directory = private_directory(tmp_path)
    content, starts, _first, _second = test_ejournal_tail.written(directory)
    install(
        monkeypatch, EmergencyJournal, "_reload", _TORN_TAIL_REFUSAL, _TORN_TAIL_REFUSAL_REMOVED
    )
    assert_bites(
        lambda: test_ejournal_tail.check_physical_reopen_refuses(directory, content, starts)
    )


def test_h2_m10_a_torn_tail_read_as_a_chain_break_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    content, starts, first, second = test_ejournal_tail.written(private_directory(tmp_path))
    install(
        monkeypatch,
        exec_journal,
        "ej_chain_verify",
        "torn = True\n                continue",
        'problems.append("EJ_INVALID_ROW")\n                continue',
    )
    assert_bites(lambda: test_ejournal_tail.check_every_torn_prefix(content, starts, first, second))


def test_h2_m11_emergency_mode_creating_core_db_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install(
        monkeypatch,
        WriterInstanceLock,
        "try_acquire",
        "create_database=False",
        "create_database=True",
    )
    assert_bites(
        lambda: test_emergency_store.check_close_all_without_core_db(tmp_path / "data", "absent")
    )


def test_h2_m12_a_paper_catch_up_dropping_the_midnight_funding_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_paper_gap.check_midnight_catch_up()
    install(monkeypatch, GapReplayCore, "_replay_bar", "for row in funding:", "for row in ():")
    assert_bites(test_paper_gap.check_midnight_catch_up)
