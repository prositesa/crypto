"""Mutation run for PR #34 (release_model.py) on a scratch copy inside the worktree."""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-8")
ORIG = WT / "src" / "trader_domain" / "release_model.py"
SCRATCH_SRC = WT / ".cache" / "mut34" / "src"
SCRATCH = SCRATCH_SRC / "trader_domain" / "release_model.py"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
TEST = "tests/unit/domain/test_release_model.py"
LOG = Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\g1\34\mutation-log.txt")

MUTANTS: list[tuple[str, str, str, str]] = [
    (
        "M01",
        "begin_activation: BRAIN_ARMED guard removed",
        "    if facts.brain_release and not facts.brain_disarmed:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.BRAIN_ARMED)\n",
        "",
    ),
    (
        "M02",
        "begin_activation: UPDATE_HOLD_REQUIRED guard removed (activate with LIVE RUNNING)",
        "    if not facts.brain_release and facts.live_authorized and not facts.update_hold:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.UPDATE_HOLD_REQUIRED)\n",
        "",
    ),
    (
        "M03",
        "begin_activation: brain-release exemption from UPDATE_HOLD dropped",
        "    if not facts.brain_release and facts.live_authorized and not facts.update_hold:\n",
        "    if facts.live_authorized and not facts.update_hold:\n",
    ),
    (
        "M04",
        "DISK_FREE_MIN_GIB 10 -> 11",
        "DISK_FREE_MIN_GIB: Final = 10\n",
        "DISK_FREE_MIN_GIB: Final = 11\n",
    ),
    (
        "M05",
        "begin_activation: ORDER_IN_FLIGHT guard removed",
        "    if facts.order_unknown:\n"
        "        raise ReleaseRefusalError(ReleaseRefusalCode.ORDER_IN_FLIGHT)\n",
        "",
    ),
    (
        "M06",
        "CRASH_ROLLBACK_LIMIT 3 -> 4",
        "CRASH_ROLLBACK_LIMIT: Final = 3\n",
        "CRASH_ROLLBACK_LIMIT: Final = 4\n",
    ),
    (
        "M07",
        "crash comparison >= -> >",
        "crashes_in_10m >= CRASH_ROLLBACK_LIMIT",
        "crashes_in_10m > CRASH_ROLLBACK_LIMIT",
    ),
    (
        "M08",
        "crash rule checked at G7 instead of G8",
        "(gate is ReleaseGate.G8 and crashes_in_10m",
        "(gate is ReleaseGate.G7 and crashes_in_10m",
    ),
    (
        "M09",
        "ROLLED_BACK / STUCK_SAFE choice inverted",
        "ReleaseState.ROLLED_BACK if previous_schema_supported else",
        "ReleaseState.ROLLED_BACK if not previous_schema_supported else",
    ),
    (
        "M10",
        "G8 crash rollback ignores an unsupported previous schema (ROLLED_BACK, not STUCK_SAFE)",
        "ReleaseState.ROLLED_BACK if previous_schema_supported else",
        "ReleaseState.ROLLED_BACK if (previous_schema_supported or passed) else",
    ),
    (
        "M11",
        "skip G5: a failed G5 counts as passed",
        "    if not passed or (gate is",
        "    if (not passed and gate is not ReleaseGate.G5) or (gate is",
    ),
    (
        "M12",
        "rollback / STUCK_SAFE voids the lva_ and UPDATE_HOLD",
        "        return replace(progress, state=state, next_gate=None)\n",
        "        return replace(\n"
        "            progress, state=state, next_gate=None, live_authorized=False, update_hold=False\n"
        "        )\n",
    ),
    (
        "M13",
        "ACTIVE voids the lva_ and UPDATE_HOLD",
        "        return replace(progress, state=ReleaseState.ACTIVE, next_gate=None, history=history)\n",
        "        return replace(\n"
        "            progress, state=ReleaseState.ACTIVE, next_gate=None, history=history,\n"
        "            live_authorized=False, update_hold=False,\n"
        "        )\n",
    ),
    (
        "M14",
        "a passed gate stays in ACTIVATING; HEALTH_WAIT is never entered",
        "        state=ReleaseState.HEALTH_WAIT,\n        next_gate=ReleaseGate(gate.value + 1),\n",
        "        state=ReleaseState.ACTIVATING,\n        next_gate=ReleaseGate(gate.value + 1),\n",
    ),
    (
        "M15",
        "apply_gate: native-bool check on passed removed",
        '    _bool(passed, "passed")\n',
        "",
    ),
    (
        "M16",
        "ReleaseFacts: positions_verified dropped from the native-bool check",
        '            "positions_verified",\n',
        "",
    ),
    (
        "M17",
        "ReleaseProgress: LIVE-requires-UPDATE_HOLD invariant removed",
        "        if (\n"
        "            self.state is not ReleaseState.INSTALLED\n"
        "            and self.live_authorized\n"
        "            and not self.brain_release\n"
        "            and not self.update_hold\n"
        "        ):\n"
        '            raise ValueError("LIVE requires UPDATE_HOLD after activation starts")\n',
        "",
    ),
    (
        "M18",
        "ReleaseProgress: HEALTH_WAIT-requires-history check removed",
        "            if self.state is ReleaseState.HEALTH_WAIT and not self.history:\n"
        '                raise ValueError("HEALTH_WAIT requires completed gate history")\n',
        "",
    ),
    (
        "M19",
        "ReleaseProgress: ordered-gate-prefix check removed",
        "        if self.history != tuple(ReleaseGate)[: len(self.history)]:\n"
        '            raise ValueError("history must be an ordered gate prefix")\n',
        "",
    ),
    (
        "M20",
        "rollback / STUCK_SAFE wipes the passed-gate history",
        "        return replace(progress, state=state, next_gate=None)\n",
        "        return replace(progress, state=state, next_gate=None, history=())\n",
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
    )
    tail = [line for line in proc.stdout.splitlines() if line.strip()]
    failed = [line for line in proc.stdout.splitlines() if line.startswith("FAILED ")]
    summary = tail[-1] if tail else proc.stderr[-400:]
    return proc.returncode, summary + ("\n    " + "\n    ".join(failed[:6]) if failed else "")


def main() -> int:
    orig_bytes = ORIG.read_bytes()
    orig_hash = sha(orig_bytes)
    if SCRATCH_SRC.exists():
        shutil.rmtree(SCRATCH_SRC)
    (SCRATCH_SRC / "trader_domain").mkdir(parents=True)
    shutil.copyfile(WT / "src" / "trader_domain" / "__init__.py", SCRATCH_SRC / "trader_domain" / "__init__.py")
    shutil.copyfile(ORIG, SCRATCH)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SCRATCH_SRC)
    env.pop("PYTHONHOME", None)
    probe = subprocess.run(
        [PY, "-c", "import trader_domain.release_model as m; print(m.__file__)"],
        cwd=WT, env=env, capture_output=True, text=True,
    )
    lines = [
        f"PR #34 mutation run, commit 9eb981346af2c19b59043ead899ea36fa9ff98b7",
        f"original sha256 {orig_hash}",
        f"module resolved to: {probe.stdout.strip()}",
    ]
    rc, summary = run_tests(env)
    lines.append(f"BASELINE rc={rc} {summary}")
    if rc != 0:
        print("\n".join(lines))
        return 1
    text = orig_bytes.decode("utf-8")
    for mid, desc, old, new in MUTANTS:
        count = text.count(old)
        if count != 1:
            lines.append(f"{mid} SETUP-ERROR old string occurs {count} times: {desc}")
            continue
        SCRATCH.write_bytes(text.replace(old, new).encode("utf-8"))
        rc, summary = run_tests(env)
        verdict = "KILLED" if rc != 0 else "SURVIVED"
        lines.append(f"{mid} {verdict} rc={rc} | {desc}\n    {summary}")
        shutil.copyfile(ORIG, SCRATCH)
        if sha(SCRATCH.read_bytes()) != orig_hash:
            lines.append(f"{mid} RESTORE-FAILED")
            break
    lines.append(f"scratch restored sha256 {sha(SCRATCH.read_bytes())}")
    lines.append(f"worktree original sha256 {sha(ORIG.read_bytes())}")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
