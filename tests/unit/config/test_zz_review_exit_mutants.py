"""SCRATCH (review only, never committed): mutants of the Phase 5 exit-name registration.

Each case mutates the container's snapshot copy of keys.py, runs the registration tests in a child
pytest, and restores the original bytes. A case passes when its mutant is KILLED (M00, the
unmutated baseline, passes when the child is GREEN).
"""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

import trader.config.keys as keys_module

TARGET = Path(keys_module.__file__)
WORK = Path(__file__).resolve().parents[3]
TESTS = (
    "tests/unit/config/test_posture_and_phase_gate.py",
    "tests/unit/config/test_loader_fail_closed.py",
)
AR = '    "live_writes_enabled",\n'
FIVE = "        5: (*PHASE_5_EXIT_NAMES, *COMMON_EXIT_NAMES),"
ALL = "PHASE_5_EXIT_NAMES: Final = (*PHASE_5_AR_EXIT_NAMES, *PHASE_5_PLAN_EXIT_NAMES)"
CAT = (
    "    # AMENDMENT 5, E19: zero categorical safe-box gate refusals in every campaign.\n"
    '    "categorical_gate_refusals",\n'
)
MUTANTS: dict[str, list[tuple[str, str]]] = {
    "M00": [],
    "M01": [('    "duplicate_orders",\n    "unprotected_after_recovery",\n',
             '    "unprotected_after_recovery",\n    "duplicate_orders",\n')],
    "M02": [(AR, '    "live_writes_disabled",\n')],
    "M03": [('    "required_sim_contracts",\n)', ")")],
    "M04": [(AR, ""), ("PHASE_5_PLAN_EXIT_NAMES: Final = (\n",
                       "PHASE_5_PLAN_EXIT_NAMES: Final = (\n" + AR)],
    "M05": [('    "categorical_gate_refusals",\n', "")],
    "M06": [('    "user_acceptance_checks",\n', "")],
    "M07": [('    "hardening_h2_pass",\n', '    "hardening_h1_pass",\n')],
    "M08": [('    "p_file_limits",\n', '    "p_file_limit",\n')],
    "M09": [('    "router_arm64_green",\n', "")],
    "M10": [(ALL, "PHASE_5_EXIT_NAMES: Final = (*PHASE_5_PLAN_EXIT_NAMES, *PHASE_5_AR_EXIT_NAMES)")],
    "M11": [(ALL, "PHASE_5_EXIT_NAMES: Final = (*PHASE_5_AR_EXIT_NAMES,)")],
    "M12": [(FIVE, "        5: PHASE_5_EXIT_NAMES,")],
    "M13": [(FIVE, "        5: (*COMMON_EXIT_NAMES, *PHASE_5_EXIT_NAMES),")],
    "M14": [(FIVE, "        6: (*PHASE_5_EXIT_NAMES, *COMMON_EXIT_NAMES),")],
    "M15": [(FIVE + "\n", "")],
    "M16": [(FIVE, "        5: (*PHASE_4_EXIT_NAMES, *COMMON_EXIT_NAMES),")],
    "M17": [('    "verifier_v_pass",\n', '    "verifier_pass",\n')],
    "M18": [('    "user_acceptance_checks",\n)',
             '    "user_acceptance_checks",\n    "user_approval",\n)')],
    "M19": [('    "container_checks_green",\n', "")],
    "M20": [('    "required_sim_contracts",\n)',
             '    "required_sim_contracts",\n    "categorical_gate_refusals",\n)'),
            (CAT, "    # AMENDMENT 5, E19: zero categorical safe-box gate refusals in every campaign.\n")],
}


@pytest.mark.parametrize("mutant", sorted(MUTANTS))
def test_mutant(mutant: str) -> None:
    original = TARGET.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    text = original.decode("utf-8")
    for old, new in MUTANTS[mutant]:
        assert text.count(old) == 1, (mutant, old)
        text = text.replace(old, new)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        TARGET.write_bytes(text.encode("utf-8"))
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS],
            cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", timeout=600,
            check=False,
        )
    finally:
        TARGET.write_bytes(original)
    assert hashlib.sha256(TARGET.read_bytes()).hexdigest() == digest
    summary = done.stdout.strip().splitlines()[-1:] if done.stdout else []
    failed = [line for line in done.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))]
    if mutant == "M00":
        assert done.returncode == 0, (summary, done.stdout[-1500:])
    else:
        assert done.returncode != 0, f"SURVIVED {mutant}: {summary}"
        print(mutant, "KILLED", done.returncode, summary, failed[:4])
