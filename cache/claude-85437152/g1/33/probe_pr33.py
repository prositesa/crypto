"""Show original vs mutant behaviour for each surviving PR #33 mutant (scratch copy only)."""

import hashlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

DRIVER = Path(__file__).with_name("mut_pr33.py")
WT = Path(sys.argv[1]).resolve()
PY = sys.argv[2]
LOG = Path(sys.argv[3])
WORK = WT / ".cache" / "mut-pr33" / "work"
TARGET = WORK / "src" / "trader_domain" / "resume_model.py"
TRACKED = WT / "src" / "trader_domain" / "resume_model.py"
ORIG = TARGET.read_bytes()
assert ORIG == TRACKED.read_bytes()
TEXT = ORIG.decode("utf-8")

# Pull the MUTANTS table out of the driver without running it.
src = DRIVER.read_text(encoding="utf-8")
start = src.index("MUTANTS = [")
end = src.index("\n]\n", start) + 3
ns: dict[str, object] = {}
exec(src[start:end], ns)
MUTANTS = {m[0]: m for m in ns["MUTANTS"]}  # type: ignore[union-attr]

PRE = (
    "from trader_domain.resume_model import *\n"
    "from trader_domain.guard_wire import HumanResumeKind as K\n"
    "def show(label, fn):\n"
    "    try:\n"
    "        print(label, '->', repr(fn()))\n"
    "    except Exception as e:\n"
    "        print(label, '-> raises', type(e).__name__)\n"
    "ALL = dict(reconciliation_clean=True, positions_verified=True, clock_usable=True,"
    " quick_check_ok=True, emergency_journal_merged=True, same_limit_set=True,"
    " same_account=True, same_key=True)\n"
)
PROBES = {
    "M04": "a = dict(ALL); a.pop('reconciliation_clean')\n"
           "show('evaluate_resume(facts without reconciliation_clean).allowed', lambda: evaluate_resume(ResumeFacts(**a)).allowed)\n"
           "show('evaluate_resume(ResumeFacts()).reasons[0]', lambda: evaluate_resume(ResumeFacts()).reasons[0])",
    "M05": "show(\"ResumeFacts(..., same_key='False') allowed\", lambda: evaluate_resume(ResumeFacts(**{**ALL, 'same_key': 'False'})).allowed)",
    "M06": "show('ResumeFacts(crashes_in_hour=True)', lambda: ResumeFacts(crashes_in_hour=True).crashes_in_hour)\n"
           "show('evaluate_arming(True)', lambda: evaluate_arming(True))",
    "M07": "show('evaluate_arming(-5)', lambda: evaluate_arming(-5))\n"
           "show('evaluate_arming(1.5)', lambda: evaluate_arming(1.5))",
    "M08": "show('evaluate_plan_gap(-5, NOT_CROSSED)', lambda: evaluate_plan_gap(-5, InvalidationState.NOT_CROSSED))",
    "M09": "show(\"evaluate_plan_gap(1, 'NOT_CROSSED')\", lambda: evaluate_plan_gap(1, 'NOT_CROSSED'))",
    "M14": "show('ResumeDecision(allowed=False, reasons=(KEY,), urgent=False)', lambda: ResumeDecision(allowed=False, reasons=(ResumeBlock.KEY,), urgent=False).urgent)",
    "M15": "show('ResumeDecision(allowed=1, reasons=(), urgent=0)', lambda: ResumeDecision(allowed=1, reasons=(), urgent=0).allowed)",
    "M16": "show(\"ResumeDecision(..., human_trips=('STOP_LIVE',))\", lambda: ResumeDecision(allowed=False, reasons=(ResumeBlock.HUMAN_TRIP,), urgent=True, human_trips=('STOP_LIVE',)).human_trips)",
    "M18": "show('fresh_transition(previous=False, current=1)', lambda: fresh_transition(previous=False, current=1))",
    "M20": "show('ResumeFacts(human_trips=(K.STOP_LIVE,))', lambda: ResumeFacts(human_trips=(K.STOP_LIVE,)))\n"
           "show('ResumeFacts(human_trips={K.STOP_LIVE})', lambda: ResumeFacts(human_trips={K.STOP_LIVE}))\n"
           "show('ResumeFacts(human_trips=frozenset({K.STOP_LIVE})).human_trips', lambda: sorted(ResumeFacts(human_trips=frozenset({K.STOP_LIVE})).human_trips))",
}

ENV = dict(os.environ)
ENV["PYTHONPATH"] = f"{WORK / 'src'}{os.pathsep}{WORK}"
ENV["PYTHONDONTWRITEBYTECODE"] = "1"


def run(code: str) -> str:
    p = subprocess.run([PY, "-c", PRE + code], cwd=WORK, env=ENV, capture_output=True, text=True, timeout=60)
    return (p.stdout + p.stderr).strip()


out: list[str] = []
for mid, code in PROBES.items():
    _, desc, old, new = MUTANTS[mid]
    out.append(f"{mid}: {desc}")
    out.append("  original: " + run(code).replace("\n", "\n            "))
    TARGET.write_bytes(TEXT.replace(old, new).encode("utf-8"))
    try:
        out.append("  mutant:   " + run(code).replace("\n", "\n            "))
    finally:
        TARGET.write_bytes(ORIG)
    assert TARGET.read_bytes() == ORIG
assert TRACKED.read_bytes() == ORIG
out.append("restored byte-exact: sha256 " + hashlib.sha256(ORIG).hexdigest())
report = "\n".join(out) + "\n"
LOG.write_text(report, encoding="utf-8")
print(report)
