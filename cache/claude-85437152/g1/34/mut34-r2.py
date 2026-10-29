"""Mutation run 2 for PR #34 (release_model.py) after the review fixes.

The scratch copy lives in the OS temp dir (never under the shared .cache); the worktree source is
only read, and its sha256 is checked before and after.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-15")
ORIG = WT / "src" / "trader_domain" / "release_model.py"
SCRATCH_SRC = Path(tempfile.gettempdir()) / "claude-85437152-mut34-r2" / "src"
SCRATCH = SCRATCH_SRC / "trader_domain" / "release_model.py"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
TEST = "tests/unit/domain/test_release_model.py"
LOG = Path(sys.argv[1])

# (id, plan mutation or "", description, old, new)
MUTANTS: list[tuple[str, str, str, str, str]] = [
    # --- the FN31 plan mutations (PLAN.md :1547) ---
    (
        "P1",
        "skip G5",
        "a failed G5 counts as passed",
        "    failed = not passed or (gate is",
        "    failed = (not passed and gate is not ReleaseGate.G5) or (gate is",
    ),
    (
        "P2",
        "activate with LIVE RUNNING",
        "UPDATE_HOLD_REQUIRED guard removed",
        "    if not facts.brain_release and facts.live_authorized and not facts.update_hold:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.UPDATE_HOLD_REQUIRED)\n",
        "",
    ),
    (
        "P2b",
        "activate with LIVE RUNNING",
        "progress LIVE-requires-UPDATE_HOLD invariant removed",
        "        if (\n"
        "            self.state is not ReleaseState.INSTALLED\n"
        "            and self.lva_at_start\n"
        "            and not self.brain_release\n"
        "            and not self.update_hold\n"
        "        ):\n"
        '            raise ValueError("LIVE requires UPDATE_HOLD after activation starts")\n',
        "",
    ),
    (
        "P3",
        "a rollback across the schema",
        "schema choice inverted",
        "        if not previous_schema_supported:\n",
        "        if previous_schema_supported:\n",
    ),
    (
        "P3b",
        "a rollback across the schema",
        "(old M10) G8 crash rollback ignores an unsupported previous schema",
        "        if not previous_schema_supported:\n",
        "        if not (previous_schema_supported or passed):\n",
    ),
    (
        "P3c",
        "a rollback across the schema",
        "schema refusal ignored: always roll back",
        "        if not previous_schema_supported:\n",
        "        if False:\n",
    ),
    (
        "P4",
        "the lva_ voided by UPDATE_HOLD",
        "the switch back voids the lva_ and UPDATE_HOLD",
        "            state=ReleaseState.ROLLING_BACK,\n"
        "            next_gate=GATE_ORDER[0],\n"
        "            failed_gate=gate,\n",
        "            state=ReleaseState.ROLLING_BACK,\n"
        "            next_gate=GATE_ORDER[0],\n"
        "            failed_gate=gate,\n"
        "            lva_at_start=False,\n"
        "            update_hold=False,\n",
    ),
    (
        "P4b",
        "the lva_ voided by UPDATE_HOLD",
        "ACTIVE voids the lva_ and UPDATE_HOLD",
        "        return replace(progress, state=ReleaseState.ACTIVE, next_gate=None, history=history)\n",
        "        return replace(\n"
        "            progress, state=ReleaseState.ACTIVE, next_gate=None, history=history,\n"
        "            lva_at_start=False, update_hold=False,\n"
        "        )\n",
    ),
    (
        "P4c",
        "the lva_ voided by UPDATE_HOLD",
        "STUCK_SAFE (schema) voids the lva_ and UPDATE_HOLD",
        "                progress, state=ReleaseState.STUCK_SAFE, next_gate=None, failed_gate=gate\n",
        "                progress, state=ReleaseState.STUCK_SAFE, next_gate=None, failed_gate=gate,\n"
        "                lva_at_start=False, update_hold=False,\n",
    ),
    # --- review findings ---
    (
        "R1",
        "",
        "fail-open default: positions_verified defaults to True",
        "    positions_verified: bool\n",
        "    positions_verified: bool = True\n",
    ),
    (
        "R1b",
        "",
        "fail-open default: disk_free_gib defaults to 10",
        "    disk_free_gib: int\n",
        "    disk_free_gib: int = 10\n",
    ),
    (
        "R1c",
        "",
        "fail-open default: live_authorized defaults to False",
        "    live_authorized: bool\n    update_hold: bool\n    brain_release: bool\n",
        "    live_authorized: bool = False\n    update_hold: bool\n    brain_release: bool\n",
    ),
    (
        "R2",
        "",
        "resume_path: STUCK_SAFE resumes through the predicate",
        "    if progress.human_stop or progress.state is ReleaseState.STUCK_SAFE:\n",
        "    if progress.human_stop:\n",
    ),
    (
        "R2b",
        "",
        "resume_path: a recorded human stop is ignored",
        "    if progress.human_stop or progress.state is ReleaseState.STUCK_SAFE:\n",
        "    if progress.state is ReleaseState.STUCK_SAFE:\n",
    ),
    (
        "R2c",
        "",
        "resume_path: ROLLING_BACK resumes before the rollback gates finish",
        "    if progress.state in (ReleaseState.ACTIVE, ReleaseState.ROLLED_BACK):\n",
        "    if progress.state in (\n"
        "        ReleaseState.ACTIVE, ReleaseState.ROLLED_BACK, ReleaseState.ROLLING_BACK\n"
        "    ):\n",
    ),
    (
        "R2d",
        "",
        "resume_path: ROLLED_BACK waits forever (no predicate path)",
        "    if progress.state in (ReleaseState.ACTIVE, ReleaseState.ROLLED_BACK):\n",
        "    if progress.state in (ReleaseState.ACTIVE,):\n",
    ),
    (
        "R3",
        "",
        "a failed rollback gate counts as ROLLED_BACK",
        "            state=ReleaseState.STUCK_SAFE,\n"
        "            next_gate=None,\n"
        "            rollback_failed_gate=gate,\n",
        "            state=ReleaseState.ROLLED_BACK,\n"
        "            next_gate=None,\n"
        "            rollback_history=GATE_ORDER,\n",
    ),
    (
        "R3b",
        "",
        "the rollback phase ignores the G8 crash limit",
        "        return _rollback_gate(progress, gate, failed=failed)\n",
        "        return _rollback_gate(progress, gate, failed=not passed)\n",
    ),
    (
        "R3c",
        "",
        "a forward failure skips the rollback gates (straight to ROLLED_BACK)",
        "            state=ReleaseState.ROLLING_BACK,\n"
        "            next_gate=GATE_ORDER[0],\n"
        "            failed_gate=gate,\n",
        "            state=ReleaseState.ROLLED_BACK,\n"
        "            next_gate=None,\n"
        "            failed_gate=gate,\n"
        "            rollback_history=GATE_ORDER,\n",
    ),
    (
        "R4",
        "",
        "HALT_ACTIVE refusal removed",
        "    if facts.halt_active:\n        raise ReleaseRefusalError(ReleaseRefusalCode.HALT_ACTIVE)\n",
        "",
    ),
    (
        "R4b",
        "",
        "HUMAN_STOP_ACTIVE refusal removed",
        "    if facts.human_stop_active:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.HUMAN_STOP_ACTIVE)\n",
        "",
    ),
    (
        "R4c",
        "",
        "LVA_VOIDED refusal removed (hold with a voided lva_ starts)",
        "    if facts.update_hold and not facts.live_authorized:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.LVA_VOIDED)\n",
        "",
    ),
    (
        "R5",
        "",
        "record_human_stop records nothing",
        "    return replace(progress, human_stop=True)\n",
        "    return progress\n",
    ),
    (
        "R5b",
        "",
        "lva_kept ignores a recorded human stop",
        "        return self.lva_at_start and not self.human_stop\n",
        "        return self.lva_at_start\n",
    ),
    (
        "R5c",
        "",
        "ACTIVE clears a recorded human stop",
        "        return replace(progress, state=ReleaseState.ACTIVE, next_gate=None, history=history)\n",
        "        return replace(\n"
        "            progress, state=ReleaseState.ACTIVE, next_gate=None, history=history,\n"
        "            human_stop=False,\n"
        "        )\n",
    ),
    (
        "R5d",
        "",
        "record_human_stop accepted on INSTALLED",
        "    if progress.state is ReleaseState.INSTALLED:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.ACTIVATION_STATE)\n"
        "    return replace(progress, human_stop=True)\n",
        "    return replace(progress, human_stop=True)\n",
    ),
    (
        "R6",
        "",
        "(old M15) apply_gate: native-bool check on passed removed",
        '    _bool(passed, "passed")\n',
        "",
    ),
    (
        "R6b",
        "",
        "apply_gate: native-bool check on previous_schema_supported removed",
        '    _bool(previous_schema_supported, "previous_schema_supported")\n',
        "",
    ),
    (
        "R6c",
        "",
        "apply_gate: crashes_in_10m check removed",
        '    _nonnegative(crashes_in_10m, "crashes_in_10m")\n',
        "",
    ),
    (
        "R7",
        "",
        "(old M16) ReleaseFacts: positions_verified dropped from the native-bool check",
        '    "positions_verified",\n    "snapshot_complete",\n',
        '    "snapshot_complete",\n',
    ),
    (
        "R7b",
        "",
        "ReleaseFacts: halt_active dropped from the native-bool check",
        '    "halt_active",\n    "human_stop_active",\n    "order_in_flight",\n',
        '    "human_stop_active",\n    "order_in_flight",\n',
    ),
    (
        "R7c",
        "",
        "ReleaseProgress: human_stop dropped from the native-bool check",
        '            "brain_disarmed",\n            "human_stop",\n',
        '            "brain_disarmed",\n',
    ),
    # --- the first run's other mutants, ported ---
    (
        "M01",
        "",
        "BRAIN_ARMED guard removed",
        "    if facts.brain_release and not facts.brain_disarmed:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.BRAIN_ARMED)\n",
        "",
    ),
    (
        "M03",
        "",
        "brain-release exemption from UPDATE_HOLD dropped",
        "    if not facts.brain_release and facts.live_authorized and not facts.update_hold:\n",
        "    if facts.live_authorized and not facts.update_hold:\n",
    ),
    (
        "M04",
        "",
        "DISK_FREE_MIN_GIB 10 -> 11",
        "DISK_FREE_MIN_GIB: Final = 10\n",
        "DISK_FREE_MIN_GIB: Final = 11\n",
    ),
    (
        "M05",
        "",
        "ORDER_IN_FLIGHT guard removed",
        "    if facts.order_in_flight:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.ORDER_IN_FLIGHT)\n",
        "",
    ),
    (
        "M05b",
        "",
        "UNPROTECTED guard removed",
        "    if not facts.positions_verified:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.UNPROTECTED)\n",
        "",
    ),
    (
        "M05c",
        "",
        "SNAPSHOT_REQUIRED guard removed",
        "    if not facts.snapshot_complete:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.SNAPSHOT_REQUIRED)\n",
        "",
    ),
    (
        "M05d",
        "",
        "SELFCHECK_FAILED guard removed",
        "    if not facts.selfcheck_passed:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.SELFCHECK_FAILED)\n",
        "",
    ),
    (
        "M06",
        "",
        "CRASH_ROLLBACK_LIMIT 3 -> 4",
        "CRASH_ROLLBACK_LIMIT: Final = 3\n",
        "CRASH_ROLLBACK_LIMIT: Final = 4\n",
    ),
    (
        "M07",
        "",
        "crash comparison >= -> >",
        "crashes_in_10m >= CRASH_ROLLBACK_LIMIT",
        "crashes_in_10m > CRASH_ROLLBACK_LIMIT",
    ),
    (
        "M08",
        "",
        "crash rule checked at G7 instead of G8",
        "(gate is ReleaseGate.G8 and crashes_in_10m",
        "(gate is ReleaseGate.G7 and crashes_in_10m",
    ),
    (
        "M14",
        "",
        "a passed gate stays in ACTIVATING; HEALTH_WAIT is never entered",
        "        state=ReleaseState.HEALTH_WAIT,\n        next_gate=GATE_ORDER[len(history)],\n",
        "        state=ReleaseState.ACTIVATING,\n        next_gate=GATE_ORDER[len(history)],\n",
    ),
    (
        "M18",
        "",
        "HEALTH_WAIT-requires-a-passed-gate check removed",
        "        if self.state is ReleaseState.HEALTH_WAIT and not self.history:\n"
        '            raise ValueError("HEALTH_WAIT requires a passed gate")\n',
        "",
    ),
    (
        "M19",
        "",
        "ordered-gate-prefix check removed",
        "    if gates != GATE_ORDER[: len(gates)]:\n"
        '        raise ValueError(f"{what} must be an ordered gate prefix")\n',
        "",
    ),
    (
        "M20",
        "",
        "the switch back wipes the passed-gate history",
        "            state=ReleaseState.ROLLING_BACK,\n"
        "            next_gate=GATE_ORDER[0],\n"
        "            failed_gate=gate,\n",
        "            state=ReleaseState.ROLLING_BACK,\n"
        "            next_gate=GATE_ORDER[0],\n"
        "            failed_gate=gate,\n"
        "            history=(),\n",
    ),
    (
        "M21",
        "",
        "STUCK_SAFE schema refusal may carry rollback gates",
        "        if self.state is ReleaseState.STUCK_SAFE and self.rollback_history:\n"
        '            raise ValueError("a schema refusal never starts the rollback gates")\n',
        "",
    ),
    (
        "M22",
        "",
        "ROLLED_BACK without every rollback gate passed",
        "        if self.state is ReleaseState.ROLLED_BACK and self.rollback_history != GATE_ORDER:\n"
        '            raise ValueError("ROLLED_BACK requires every rollback gate passed")\n',
        "",
    ),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_tests(env: dict[str, str]) -> tuple[int, str]:
    proc = subprocess.run(
        [PY, "-m", "pytest", TEST, "-q", "-p", "no:cacheprovider", "--no-header", "-rN"],
        cwd=WT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    summary = lines[-1] if lines else proc.stderr[-400:]
    return proc.returncode, summary


def main() -> int:
    orig_bytes = ORIG.read_bytes()
    orig_hash = sha(orig_bytes)
    head = subprocess.run(
        ["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    if SCRATCH_SRC.exists():
        shutil.rmtree(SCRATCH_SRC)
    (SCRATCH_SRC / "trader_domain").mkdir(parents=True)
    shutil.copyfile(
        WT / "src" / "trader_domain" / "__init__.py", SCRATCH_SRC / "trader_domain" / "__init__.py"
    )
    shutil.copyfile(ORIG, SCRATCH)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SCRATCH_SRC)
    env.pop("PYTHONHOME", None)
    probe = subprocess.run(
        [PY, "-c", "import trader_domain.release_model as m; print(m.__file__)"],
        cwd=WT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    lines = [
        f"PR #34 mutation run 2 (after the review fixes); worktree HEAD {head} + working tree",
        f"release_model.py sha256 {orig_hash}",
        f"tests sha256 {sha((WT / TEST).read_bytes())}",
        f"module resolved to: {probe.stdout.strip()}",
    ]
    rc, summary = run_tests(env)
    lines.append(f"BASELINE rc={rc} {summary}")
    if rc != 0:
        print("\n".join(lines))
        return 1
    text = orig_bytes.decode("utf-8")
    survived = 0
    for mid, plan, desc, old, new in MUTANTS:
        count = text.count(old)
        label = f"{mid} [plan: {plan}]" if plan else mid
        if count != 1:
            lines.append(f"{label} SETUP-ERROR old string occurs {count} times: {desc}")
            survived += 1
            continue
        SCRATCH.write_bytes(text.replace(old, new).encode("utf-8"))
        rc, summary = run_tests(env)
        verdict = "KILLED" if rc != 0 else "SURVIVED"
        survived += verdict == "SURVIVED"
        lines.append(f"{label} {verdict} rc={rc} | {desc}\n    {summary}")
        shutil.copyfile(ORIG, SCRATCH)
        if sha(SCRATCH.read_bytes()) != orig_hash:
            lines.append(f"{mid} RESTORE-FAILED")
            survived += 1
            break
    lines.append(f"mutants {len(MUTANTS)}, survived or not run {survived}")
    lines.append(f"worktree source sha256 after the run {sha(ORIG.read_bytes())}")
    shutil.rmtree(SCRATCH_SRC.parent)
    print("\n".join(lines))
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if survived == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
