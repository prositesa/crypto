"""Mutation re-run for the PR #33 review fixes (src/trader_domain/resume_model.py).

Mutates ONLY a scratch copy in the OS temp scratchpad, restores it byte-exact after every
mutant, and verifies the SHA-256 of both the scratch copy and the tracked file.
Usage: python mut_pr33_fix.py <worktree> <python> <log> <scratch-dir>
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path(sys.argv[1]).resolve()
PY = sys.argv[2]
LOG = Path(sys.argv[3])
WORK = Path(sys.argv[4]).resolve()
REL = Path("src/trader_domain/resume_model.py")
TEST = "tests/unit/domain/test_resume_model.py"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


TRACKED = WT / REL
TRACKED_SHA = sha(TRACKED)

if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)
shutil.copy2(WT / "pyproject.toml", WORK / "pyproject.toml")
shutil.copytree(WT / "src" / "trader_domain", WORK / "src" / "trader_domain")
for rel in (
    "tests/__init__.py",
    "tests/conftest.py",
    "tests/unit/__init__.py",
    "tests/unit/domain/__init__.py",
    TEST,
):
    (WORK / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(WT / rel, WORK / rel)

TARGET = WORK / REL
ORIG = TARGET.read_bytes()
ORIG_SHA = hashlib.sha256(ORIG).hexdigest()
assert ORIG_SHA == TRACKED_SHA
TEXT = ORIG.decode("utf-8")

MUTANTS = [
    ("M01", "CRASH_LOOP_LIMIT 10 -> 11",
     "CRASH_LOOP_LIMIT: Final = 10", "CRASH_LOOP_LIMIT: Final = 11"),
    ("M02", "crash loop '>' -> '>='",
     "if facts.crashes_in_hour > CRASH_LOOP_LIMIT:", "if facts.crashes_in_hour >= CRASH_LOOP_LIMIT:"),
    ("M03", "drop the KEY row from _FACTS (same_key never checked)",
     '    (ResumeBlock.KEY, "same_key"),\n', ""),
    ("M04", "ResumeFacts gains a default reconciliation_clean = True (missing evidence passes)",
     "    reconciliation_clean: bool\n", "    reconciliation_clean: bool = True\n"),
    ("M04b", "ResumeFacts gains a default human_trips = frozenset() (pending stop forgotten)",
     "    human_trips: frozenset[HumanResumeKind]\n",
     "    human_trips: frozenset[HumanResumeKind] = frozenset()\n"),
    ("M04c", "ResumeFacts gains a default crashes_in_hour = 0 (crash loop forgotten)",
     "    crashes_in_hour: int\n", "    crashes_in_hour: int = 0\n"),
    ("M04d", "ResumeFacts accepts positional facts (kw_only=True -> False)",
     "@dataclass(frozen=True, slots=True, kw_only=True)",
     "@dataclass(frozen=True, slots=True, kw_only=False)"),
    ("M05", "ResumeFacts.__post_init__ native-bool check skips the last fact (same_key)",
     "        for _, field in _FACTS:\n            _bool(", "        for _, field in _FACTS[:-1]:\n            _bool("),
    ("M06", "_nonnegative accepts bool (type(value) is not int -> not isinstance)",
     "if type(value) is not int or value < 0:", "if not isinstance(value, int) or value < 0:"),
    ("M07", "evaluate_arming drops its gap_s validation",
     '    """An arming survives only a gap <= 120 seconds."""\n    _nonnegative(gap_s, "gap_s")\n',
     '    """An arming survives only a gap <= 120 seconds."""\n'),
    ("M08", "evaluate_plan_gap drops its gap_s validation",
     '    """Reload only a short gap with a proven non-crossed invalidation."""\n    _nonnegative(gap_s, "gap_s")\n',
     '    """Reload only a short gap with a proven non-crossed invalidation."""\n'),
    ("M09", "evaluate_plan_gap drops the InvalidationState type guard",
     '    if type(invalidation) is not InvalidationState:\n        raise TypeError("invalidation must be an InvalidationState")\n',
     ""),
    ("M10", "ARMING_MAX_GAP_S 120 -> 121",
     "ARMING_MAX_GAP_S: Final = 120", "ARMING_MAX_GAP_S: Final = 121"),
    ("M11", "arming '<=' -> '<'",
     "if gap_s <= ARMING_MAX_GAP_S else", "if gap_s < ARMING_MAX_GAP_S else"),
    ("M12", "plan gap 'and' -> 'or'",
     "if gap_s <= PLAN_MAX_GAP_S and invalidation", "if gap_s <= PLAN_MAX_GAP_S or invalidation"),
    ("M13", "plan gap reloads UNKNOWN (is NOT_CROSSED -> is not CROSSED)",
     "invalidation is InvalidationState.NOT_CROSSED:", "invalidation is not InvalidationState.CROSSED:"),
    ("M14", "ResumeDecision drops the allowed/urgent consistency check",
     '        if self.allowed == self.urgent:\n            raise ValueError("allowed and urgent are inconsistent")\n',
     ""),
    ("M15", "ResumeDecision drops the native-bool checks on allowed and urgent",
     '        _bool(self.allowed, "allowed")\n        _bool(self.urgent, "urgent")\n', ""),
    ("M16", "ResumeDecision drops the human_trips type check",
     '        _human_kinds(self.human_trips, tuple, "human_trips")\n', ""),
    ("M17", "evaluate_resume names pending trips in set order, not HumanResumeKind order",
     "    pending = tuple(kind for kind in HumanResumeKind if kind in trips)",
     "    pending = tuple(trips)"),
    ("M18", "fresh_transition drops the native-bool check on current",
     '    _bool(current, "current")\n', ""),
    ("M19", "fresh_transition fires on any true (ignores previous)",
     "    return not previous and current", "    return current"),
    ("M20", "_human_kinds drops the isinstance(frozenset | tuple) clause (equivalent: type() is already exact)",
     "        or not isinstance(value, frozenset | tuple)\n", ""),
    ("M21", "a crash loop no longer names ENGINE_FAULT (temporary block only)",
     "        trips.add(HumanResumeKind.ENGINE_FAULT)\n", ""),
    ("M22", "a crash loop no longer adds the CRASH_LOOP cause",
     "        reasons.append(ResumeBlock.CRASH_LOOP)\n        trips.add(", "        trips.add("),
    ("M23", "pending ignores the crash-loop ENGINE_FAULT (reads facts.human_trips)",
     "if kind in trips)", "if kind in facts.human_trips)"),
]

ENV = dict(os.environ)
ENV["PYTHONPATH"] = f"{WORK / 'src'}{os.pathsep}{WORK}"
ENV["PYTHONDONTWRITEBYTECODE"] = "1"
CMD = [PY, "-m", "pytest", TEST, "-q", "-p", "no:cacheprovider", "--no-header", "-x"]


def run() -> tuple[int, str]:
    proc = subprocess.run(CMD, cwd=WORK, env=ENV, capture_output=True, text=True, timeout=300)
    return proc.returncode, proc.stdout + proc.stderr


lines: list[str] = []
code, out = run()
lines.append(f"BASELINE rc={code} :: {out.strip().splitlines()[-1]}")
assert code == 0, out

results = []
for mid, desc, old, new in MUTANTS:
    count = TEXT.count(old)
    assert count == 1, f"{mid}: pattern occurs {count} times"
    TARGET.write_bytes(TEXT.replace(old, new).encode("utf-8"))
    assert sha(TARGET) != ORIG_SHA, f"{mid}: mutant identical to original"
    try:
        code, out = run()
    finally:
        TARGET.write_bytes(ORIG)
    assert sha(TARGET) == ORIG_SHA, f"{mid}: restore failed"
    status = "SURVIVED" if code == 0 else "KILLED"
    failed = [ln for ln in out.splitlines() if ln.startswith(("FAILED", "ERROR"))]
    summary = out.strip().splitlines()[-1] if out.strip() else ""
    results.append((mid, status))
    lines.append(f"{mid} {status} rc={code} :: {desc}")
    lines.append(f"    summary: {summary}")
    for ln in failed[:3]:
        lines.append(f"    {ln[:220]}")

code, out = run()
lines.append(f"FINAL rc={code} :: {out.strip().splitlines()[-1]}")
lines.append(f"scratch sha256 {sha(TARGET)} (orig {ORIG_SHA})")
lines.append(f"tracked sha256 {sha(TRACKED)} (orig {TRACKED_SHA})")
killed = sum(1 for _, s in results if s == "KILLED")
lines.append(f"TOTAL {len(results)} mutants, {killed} killed, {len(results) - killed} survived")
report = "\n".join(lines) + "\n"
LOG.parent.mkdir(parents=True, exist_ok=True)
LOG.write_text(report, encoding="utf-8")
print(report)
