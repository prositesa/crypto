"""Re-verify the PR #33 review findings at ebffb577e: mutants plus direct probes.

Usage: python verify_pr33_fix.py <scratch base dir>  (a git-archive copy, no .git)
"""

import os
import subprocess
import sys
from pathlib import Path

BASE = Path(sys.argv[1]).resolve()
MODULE = BASE / "src" / "trader_domain" / "resume_model.py"
TEST = "tests/unit/domain/test_resume_model.py"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
ORIGINAL = MODULE.read_text(encoding="utf-8")
ENV = dict(os.environ, PYTHONPATH=str(BASE / "src"), PYTHONDONTWRITEBYTECODE="1")

FACTS = (
    "reconciliation_clean",
    "positions_verified",
    "clock_usable",
    "quick_check_ok",
    "emergency_journal_merged",
    "same_limit_set",
    "same_account",
    "same_key",
)

MUTANTS: list[tuple[str, str, str, str]] = [
    ("F1a", "crash loop no longer names ENGINE_FAULT",
     "        trips.add(HumanResumeKind.ENGINE_FAULT)\n", ""),
    ("F1b", "crash loop drops its CRASH_LOOP cause",
     "        reasons.append(ResumeBlock.CRASH_LOOP)\n", ""),
    ("F1c", "CRASH_LOOP resumed by SYSTEM: pending ENGINE_FAULT ignored once count falls",
     "    trips = set(facts.human_trips)\n",
     "    trips = set(facts.human_trips) - {HumanResumeKind.ENGINE_FAULT}\n"),
    ("F2a", "ResumeFacts accepts positional facts (kw_only removed)",
     "@dataclass(frozen=True, slots=True, kw_only=True)\nclass ResumeFacts:",
     "@dataclass(frozen=True, slots=True)\nclass ResumeFacts:"),
    ("F2b", "human_trips defaults to frozenset()",
     "    human_trips: frozenset[HumanResumeKind]\n",
     "    human_trips: frozenset[HumanResumeKind] = frozenset()\n"),
    ("F2c", "crashes_in_hour defaults to 0",
     "    crashes_in_hour: int\n", "    crashes_in_hour: int = 0\n"),
]
for name in FACTS:
    MUTANTS.append((f"F3-{name}", f"ResumeFacts gains a default {name} = True (M04 family)",
                    f"    {name}: bool\n", f"    {name}: bool = True\n"))
MUTANTS.append(("F4-last", "native-bool check skips the last fact same_key (M05)",
                "        for _, field in _FACTS:\n            _bool(",
                "        for _, field in _FACTS[:-1]:\n            _bool("))
for name in FACTS:
    MUTANTS.append((f"F4-{name}", f"native-bool check skips {name}",
                    "            _bool(getattr(self, field), field)\n",
                    f"            if field != {name!r}:\n"
                    "                _bool(getattr(self, field), field)\n"))
MUTANTS += [
    ("F5", "evaluate_arming drops _nonnegative(gap_s) (M07)",
     '    """An arming survives only a gap <= 120 seconds."""\n    _nonnegative(gap_s, "gap_s")\n',
     '    """An arming survives only a gap <= 120 seconds."""\n'),
    ("F6", "evaluate_plan_gap drops _nonnegative(gap_s) (M08)",
     '    """Reload only a short gap with a proven non-crossed invalidation."""\n'
     '    _nonnegative(gap_s, "gap_s")\n',
     '    """Reload only a short gap with a proven non-crossed invalidation."""\n'),
    ("F7", "ResumeDecision drops the allowed/urgent check (M14)",
     "        if self.allowed == self.urgent:\n"
     '            raise ValueError("allowed and urgent are inconsistent")\n', ""),
    ("F8", "fresh_transition drops _bool(current) (M18)",
     '    _bool(current, "current")\n', ""),
]

PROBE = r'''
import trader_domain.resume_model as m
from dataclasses import replace
from trader_domain.guard_wire import HumanResumeKind as H
print("module:", m.__file__)
F = dict(reconciliation_clean=True, positions_verified=True, clock_usable=True,
         quick_check_ok=True, emergency_journal_merged=True, same_limit_set=True,
         same_account=True, same_key=True)
def run(label, fn):
    try:
        print(label, "->", repr(fn()))
    except Exception as exc:
        print(label, "-> RAISES", type(exc).__name__, str(exc)[:90])
G = None
try:
    G = m.ResumeFacts(**F, human_trips=frozenset(), crashes_in_hour=0)
except Exception as exc:
    print("GOOD build failed", exc)
run("F1 crashes=11", lambda: m.evaluate_resume(replace(G, crashes_in_hour=11)))
run("F1 crashes=0 + ENGINE_FAULT pending", lambda: m.evaluate_resume(
    replace(G, crashes_in_hour=0, human_trips=frozenset({H.ENGINE_FAULT}))))
run("F2 human_trips+crashes left out", lambda: m.evaluate_resume(m.ResumeFacts(**F)))
run("F2 human_trips left out", lambda: m.evaluate_resume(m.ResumeFacts(**F, crashes_in_hour=0)))
run("F2 crashes left out", lambda: m.evaluate_resume(m.ResumeFacts(**F, human_trips=frozenset())))
run("F2 positional", lambda: m.ResumeFacts(*([True] * 8), frozenset(), 0))
nf = {k: v for k, v in F.items() if k != "reconciliation_clean"}
run("F3 reconciliation_clean left out", lambda: m.evaluate_resume(
    m.ResumeFacts(**nf, human_trips=frozenset(), crashes_in_hour=0)))
run("F3 ResumeFacts()", lambda: m.evaluate_resume(m.ResumeFacts()))
run("F4 same_key='False'", lambda: m.evaluate_resume(replace(G, same_key="False")))
run("F5 evaluate_arming(-5)", lambda: m.evaluate_arming(-5))
run("F5 evaluate_arming(1.5)", lambda: m.evaluate_arming(1.5))
run("F6 evaluate_plan_gap(-5, NOT_CROSSED)",
    lambda: m.evaluate_plan_gap(-5, m.InvalidationState.NOT_CROSSED))
run("F7 ResumeDecision(False,(KEY,),urgent=False)",
    lambda: m.ResumeDecision(allowed=False, reasons=(m.ResumeBlock.KEY,), urgent=False))
run("F8 fresh_transition(False, 1)", lambda: m.fresh_transition(previous=False, current=1))
'''


def pytest_run() -> tuple[int, str, list[str]]:
    proc = subprocess.run(
        [PY, "-m", "pytest", TEST, "-q", "-p", "no:cacheprovider", "-x",
         "--no-header", "-rf"],
        cwd=BASE, env=ENV, capture_output=True, text=True, timeout=300,
    )
    out = proc.stdout + proc.stderr
    lines = [ln for ln in out.splitlines() if ln.strip()]
    summary = lines[-1] if lines else "<no output>"
    failed = [ln for ln in lines if ln.startswith("FAILED") or ln.startswith("ERROR")]
    return proc.returncode, summary, failed


def probe(tag: str) -> None:
    proc = subprocess.run([PY, "-c", PROBE], cwd=BASE, env=ENV, capture_output=True,
                          text=True, timeout=120)
    print(f"--- probes on {tag}")
    print((proc.stdout + proc.stderr).rstrip())


def main() -> int:
    rc, summary, failed = pytest_run()
    print(f"BASELINE rc={rc} :: {summary}")
    probe("ORIGINAL ebffb577e")
    survivors = []
    for tag, what, old, new in MUTANTS:
        count = ORIGINAL.count(old)
        if count != 1:
            print(f"{tag} NOT APPLIED (pattern count {count}) :: {what}")
            survivors.append(tag)
            continue
        MODULE.write_text(ORIGINAL.replace(old, new), encoding="utf-8")
        try:
            rc, summary, failed = pytest_run()
        finally:
            pass
        verdict = "KILLED" if rc != 0 else "SURVIVED"
        if rc == 0:
            survivors.append(tag)
        print(f"{tag} {verdict} rc={rc} :: {what}")
        print(f"    summary: {summary}")
        for ln in failed[:2]:
            print(f"    {ln[:160]}")
        if tag in {"F1a", "F1c", "F2a", "F2b", "F2c", "F3-reconciliation_clean",
                   "F4-last", "F5", "F6", "F7", "F8"}:
            probe(tag)
        MODULE.write_text(ORIGINAL, encoding="utf-8")
    assert MODULE.read_text(encoding="utf-8") == ORIGINAL
    rc, summary, _ = pytest_run()
    print(f"RESTORED rc={rc} :: {summary}")
    print("SURVIVORS:", survivors or "none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
