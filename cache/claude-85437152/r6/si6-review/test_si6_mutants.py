"""Scratch mutation runner for the SI6 review (not part of the product; deleted after the run).

Each mutant edits ONE file of the container's own snapshot of the tree (/work), runs the SI6
tests in a child pytest with no bytecode, and restores the original bytes (checked by sha256).
A test here PASSES when the mutant is KILLED (the child run fails) and FAILS when it SURVIVES.
"""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = "src/trader_safebox/guard/"
TESTS = ["tests/safebox/guard"]

MUTANTS: dict[str, tuple[str, str, str]] = {
    "M01_b1a_grace_le": (
        GUARD + "backstops.py",
        "if now_ns - item.position.grew_at_ns < B1_GRACE_NS:",
        "if now_ns - item.position.grew_at_ns <= B1_GRACE_NS:",
    ),
    "M02_b1c_15s_gt": (
        GUARD + "backstops.py",
        "now_ns - item.through_since_ns >= B1_MARK_THROUGH_NS",
        "now_ns - item.through_since_ns > B1_MARK_THROUGH_NS",
    ),
    "M03_lock_suppresses_every_event": (
        GUARD + "backstops.py",
        "own = holder == replace_holder(client_id) and status is StopStatus.CANCELED",
        "own = holder is not None",
    ),
    "M04_b1_uses_declared_stop": (
        GUARD + "backstops.py",
        "return item.position.declared_stop if row is None else row",
        "return item.position.declared_stop",
    ),
    "M05_b1a_no_core_stop_not_s1": (
        GUARD + "backstops.py",
        "if item.core_stop in {CoreStop.NONE, CoreStop.REFUSED_CATEGORICAL}:",
        "if item.core_stop in {CoreStop.REFUSED_CATEGORICAL}:",
    ),
    "M06_read_whole_close_in_flight_ignored": (
        GUARD + "backstops.py",
        "            or position.whole_close_in_flight\n",
        "",
    ),
    "M07_b2_kraken_market_from_attempt_2": (
        GUARD + "backstops.py",
        "ioc = attempt == 1 or item.venue is Venue.KRAKEN",
        "ioc = attempt == 1",
    ),
    "M08_b2_scope_ignored": (
        GUARD + "backstops.py",
        "mine = [p for p in positions if p.venue in self.scope and p.qty > 0]",
        "mine = [p for p in positions if p.qty > 0]",
    ),
    "M09_b3_s1": (
        GUARD + "backstops.py",
        "                price=band_edge(item.side, item.mark, band_bps, item.tick),\n"
        "                attribution=Attribution.MARKET_BACKSTOP,",
        "                price=band_edge(item.side, item.mark, band_bps, item.tick),\n"
        "                attribution=Attribution.S1,",
    ),
    "M10_b4_no_10s_apart": (
        GUARD + "backstops.py",
        "if now_ns - item.b4_first_ns < B4_APART_NS:",
        "if now_ns - item.b4_first_ns < 0:",
    ),
    "M11_b4_adds_not_blocked": (
        GUARD + "backstops.py",
        "item.adds_blocked = True",
        "item.adds_blocked = False",
    ),
    "M12_read_failed_keeps_off_3600s": (
        "src/trader_safebox/consent/permissions.py",
        "if now_ns - slot.last_off_ns >= OFF_VALID_NS:",
        "if now_ns - slot.last_off_ns >= 2 * OFF_VALID_NS:",
    ),
    "M13_401_transient": (
        "src/trader_safebox/consent/permissions.py",
        "status in {HTTP_TOO_MANY, HTTP_TEAPOT}:",
        "status in {HTTP_TOO_MANY, HTTP_TEAPOT, HTTP_UNAUTHORIZED}:",
    ),
    "M14_resume_survives_new_on": (
        "src/trader_safebox/consent/permissions.py",
        "self._resumes.clear()  # a later ON voids",
        "pass  # a later ON voids",
    ),
    "M15_foreign_leverage_categorical": (
        GUARD + "leverage.py",
        "code=GuardCode.LEVERAGE_CHANGED,",
        "code=GuardCode.LEVERAGE,",
    ),
    "M16_guard_lane_cap_ignored": (
        GUARD + "view.py",
        "if sum(weight for _, weight in window) + cost > cap:",
        "if sum(weight for _, weight in window) + cost > cap * 4:",
    ),
    "M17_deposit_counted_at_once": (
        GUARD + "view.py",
        "            self.held_usd += amount_usd\n",
        "            pass\n",
    ),
    "M18_resting_orders_dropped": (
        GUARD + "view.py",
        "resting = frozenset(r.symbol for r in item.orders.values() if r.state in OPEN_ORDER_STATES)",
        "resting = frozenset[str]()",
    ),
    "M19_unrestored_after_one_read": (
        GUARD + "view.py",
        "if self.equity_at_ns is None or self.positions_at_ns is None:",
        "if self.equity_at_ns is None and self.positions_at_ns is None:",
    ),
    "M20_b1a_second_read_while_pending": (
        GUARD + "backstops.py",
        "if not self.enabled or item.pending is not None:",
        "if not self.enabled:",
    ),
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _child(tmp_path: Path) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(  # noqa: S603 - the interpreter running this test, fixed arguments
        [
            sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
            f"--basetemp={tmp_path / 'child'}", *TESTS,
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )  # fmt: skip


def test_baseline_passes(tmp_path: Path) -> None:
    result = _child(tmp_path)
    tail = "\n".join(result.stdout.splitlines()[-3:])
    assert result.returncode == 0, tail
    print("BASELINE:", tail)


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_mutant_is_killed(name: str, tmp_path: Path) -> None:
    relative, old, new = MUTANTS[name]
    path = ROOT / relative
    original = path.read_bytes()
    text = original.decode()
    assert text.count(old) == 1, f"{name}: the original text occurs {text.count(old)} times"
    for cache in path.parent.glob("__pycache__"):
        for item in cache.glob(path.stem + ".*.pyc"):
            item.unlink()
    try:
        path.write_bytes(text.replace(old, new).encode())
        result = _child(tmp_path)
    finally:
        path.write_bytes(original)
    assert _sha(path.read_bytes()) == _sha(original), f"{name}: not restored byte-exact"
    lines = [line for line in result.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))]
    killed = result.returncode != 0
    print(name, "KILLED" if killed else "SURVIVED", lines[:2])
    assert killed, f"SURVIVED {name}"
