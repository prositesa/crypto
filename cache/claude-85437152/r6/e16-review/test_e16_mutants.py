"""Scratch mutation harness for the independent E16 review (never committed).

Each case mutates ONE file of the container's disposable /work snapshot, runs the E16 tests in a
subprocess and restores the original bytes (asserted byte-exact). PASS = mutant killed.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

WORK = Path(__file__).resolve().parents[1]
TESTS = (
    "tests/unit/control",
    "tests/unit/execution/test_emergency.py",
    "tests/security/test_live_unreachable.py",
)
LG = "src/trader/sys/control/live_gate.py"
AU = "src/trader/sys/control/authority.py"
GP = "src/trader/sys/control/golive_package.py"
AC = "src/trader/sys/control/actions.py"
EM = "src/trader/sys/control/emergency_mode.py"
EX = "src/trader/execution/emergency.py"

MUTANTS = [
    ("L1_guard_live_on_dropped", LG,
     "self.live_authorized and self.venue_authorized and self.guard_live_on",
     "self.live_authorized and self.venue_authorized"),
    ("L2_consent_hash_not_compared", LG,
     "            == self.guard_ceiling_set_sha256\n            == self.consent_ceiling_set_sha256\n",
     "            == self.guard_ceiling_set_sha256\n"),
    ("L3_unknown_withdrawal_read_as_off", LG,
     "withdrawal_permission_detected=view.withdrawal_permission_detected is not False,",
     "withdrawal_permission_detected=view.withdrawal_permission_detected is True,"),
    ("L4_unreadable_phase_gate_opens_lock", LG,
     "        except Exception:  # noqa: BLE001 - an unreadable phase_gate is never an open lock\n"
     "            return False",
     "        except Exception:  # noqa: BLE001 - an unreadable phase_gate is never an open lock\n"
     "            return True"),
    ("A1_package_freshness_unchecked", AU,
     '        if consent.package_sha256 != package.sha256:\n'
     '            raise AuthorityRefusedError("PACKAGE_NOT_FRESH")\n',
     ""),
    ("A2_grant_before_audit", AU,
     "        self._grant(ControlAction.GO_LIVE, record.payload(), actor)\n"
     "        self._lva = record\n        self._live_authorized = True\n",
     "        self._lva = record\n        self._live_authorized = True\n"
     "        self._grant(ControlAction.GO_LIVE, record.payload(), actor)\n"),
    ("A4_venue_void_keeps_vau", AU,
     "            dropped = self._vau.pop(venue, None)",
     "            dropped = self._vau.get(venue)"),
    ("A5_restore_ignores_stop_live", AU,
     "        if self._stop_live or self._emergency:\n            return False\n",
     ""),
    ("A6_unattested_ceiling_never_voids", AU,
     "        if not attested and self.live_authorized:",
     "        if False and not attested and self.live_authorized:"),
    ("G1_stale_permission_read_trusted", GP,
     "    if row.permission_read_utc_ns < page_opened_utc_ns:\n"
     "        return PermissionRead.UNKNOWN\n",
     ""),
    ("G2_item_count_unchecked", GP,
     "        if tuple(item.name for item in self.items) != GOLIVE_ITEMS:\n"
     '            raise GoLiveError("a GO LIVE package holds exactly the eight M§77 items")\n',
     ""),
    ("G6_unknown_permission_allows_press", GP,
     "    if any(read is not PermissionRead.OFF for _venue, read in package.withdrawal_permissions):",
     "    if any(read is PermissionRead.ON for _venue, read in package.withdrawal_permissions):"),
    ("C2_stop_live_sets_no_stop_flag", AC,
     "            VoidReason.STOP_LIVE, ControlAction.STOP_LIVE, actor=actor, deadline_ns=deadline_ns",
     "            VoidReason.TOTAL_LOSS, ControlAction.STOP_LIVE, actor=actor, deadline_ns=deadline_ns"),
    ("E2_emergency_mode_opens_a_database", EM,
     "    try:\n        config = ports.config.load()",
     "    import sqlite3  # noqa: PLC0415\n\n    sqlite3.connect(':memory:').close()\n"
     "    try:\n        config = ports.config.load()"),
    ("E3_runs_while_core_holds_lock", EM,
     "    if ports.lock.try_acquire() is not True:",
     "    if ports.lock.try_acquire() is not True and False:"),
    ("X1_begun_step_resent", EX,
     "        if state == BEGUN:\n            return StepOutcome.UNKNOWN\n",
     ""),
    ("X2_effect_without_journal", EX,
     "        except Exception:  # noqa: BLE001 - journal before effect: unrecorded means unsent\n"
     "            return StepOutcome.NOT_SENT",
     "        except Exception:  # noqa: BLE001 - journal before effect: unrecorded means unsent\n"
     "            pass"),
    ("X4_leftover_protection_cancelled_while_not_flat", EX,
     "        if flat:\n            steps += await self._cancel_by_role(",
     "        if True:\n            steps += await self._cancel_by_role("),
    ("X5_unknown_close_resent_next_attempt", EX,
     "                if outcome is StepOutcome.UNKNOWN:\n"
     "                    blocked.add((position.venue, position.symbol))",
     "                if False:\n"
     "                    blocked.add((position.venue, position.symbol))"),
    ("X7_verified_position_closed_by_emergency_stop", EX,
     "                kept.append((position.venue, position.symbol))\n"
     "                continue\n            steps.append(",
     "                kept.append((position.venue, position.symbol))\n            steps.append("),
]


def _run(tmp_path: Path) -> subprocess.CompletedProcess[bytes]:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(  # noqa: S603 - the container's own interpreter on its own snapshot
        [sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
         f"--basetemp={tmp_path / 'bt'}", *TESTS],
        cwd=WORK, env=env, capture_output=True, timeout=900, check=False,
    )


def test_baseline_passes(tmp_path: Path) -> None:
    done = _run(tmp_path)
    assert done.returncode == 0, done.stdout[-3000:].decode(errors="replace")


@pytest.mark.parametrize(("mid", "rel", "old", "new"), MUTANTS, ids=[m[0] for m in MUTANTS])
def test_mutant_is_killed(mid: str, rel: str, old: str, new: str, tmp_path: Path) -> None:
    target = WORK / rel
    original = target.read_bytes()
    text = original.decode("utf-8")
    assert text.count(old) == 1, f"{mid}: anchor count {text.count(old)}"
    try:
        target.write_bytes(text.replace(old, new).encode("utf-8"))
        done = _run(tmp_path)
    finally:
        target.write_bytes(original)
    assert target.read_bytes() == original
    out = done.stdout.decode(errors="replace")
    tail = "\n".join(line for line in out.splitlines() if line.startswith(("FAILED", "ERROR")))
    print(f"{mid}: rc={done.returncode} {tail[:400]}")
    assert done.returncode != 0, f"{mid} SURVIVED (all E16 tests passed)"
