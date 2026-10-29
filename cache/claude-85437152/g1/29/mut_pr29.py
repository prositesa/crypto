"""Mutation run for PR #29 (outage_model.py) on a scratch copy inside the worktree."""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-10")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SRC = WT / "src" / "trader_domain"
SCRATCH = WT / ".tmp-mut" / "src"
TARGET = SCRATCH / "trader_domain" / "outage_model.py"
TEST = "tests/unit/domain/test_outage_model.py"
LOG = Path(sys.argv[1])

MUTANTS: list[tuple[str, str, str, str]] = [
    ("M01", "_ms: drop negative guard",
     "if type(value) is not int or value < 0:", "if type(value) is not int:"),
    ("M02", "_ms: accept bool (isinstance instead of exact type)",
     "if type(value) is not int or value < 0:", "if not isinstance(value, int) or value < 0:"),
    ("M03", "_positive: accept zero price",
     "if number <= 0:", "if number < 0:"),
    ("M04", "PositionState: drop symbol pattern check",
     "if type(self.symbol) is not str or _SYMBOL.fullmatch(self.symbol) is None:",
     "if type(self.symbol) is not str:"),
    ("M05", "OutageWindow: accept zero-length window",
     "if self.end_ms <= self.start_ms:", "if self.end_ms < self.start_ms:"),
    ("M06", "OutageWindow: drop precision_s type check",
     "if type(self.precision_s) is not int or self.precision_s <= 0:",
     "if self.precision_s <= 0:"),
    ("M07", "PositionState: drop mark_price positivity check",
     "            _positive(self.mark_price, \"mark_price\")",
     "            pass"),
    ("M08", "PositionState: drop protection type check",
     "if type(self.protection) is not ProtectionState:", "if False:"),
    ("M09", "OutageRecord: drop window containment of container/recovered/protected",
     "if moment is not None and not self.window.contains(moment):", "if False:"),
    ("M10", "OutageRecord: drop 'cannot precede container_start_ms' for recovered/protected",
     "if moment is not None and moment < container:", "if False:"),
    ("M11", "OutageRecord: drop nvme_wait_ms validation",
     "_optional_ms(self.nvme_wait_ms, \"nvme_wait_ms\")", "pass"),
    ("M12", "OutageRecord: drop boot_class type check",
     "if type(self.boot_class) is not BootClass:", "if False:"),
    ("M13", "OutageRecord: drop window type check",
     "if type(self.window) is not OutageWindow:", "if False:"),
    ("M14", "events: drop OutageEvent row type check",
     "if type(event) is not OutageEvent:", "if False:"),
    ("M15", "events: refuse simultaneous events (< to <=)",
     "if event.at_ms < previous:", "if event.at_ms <= previous:"),
    ("M16", "positions: drop PositionState row type check",
     "any(type(row) is not PositionState for row in positions)", "False"),
    ("M17", "after evidence: stop at first unverified row (continue -> return)",
     "            if moment is None:\n                continue",
     "            if moment is None:\n                return"),
    ("M18", "all_protected: always True for a known set",
     "return all(row.protection is ProtectionState.VERIFIED for row in self.positions_after)",
     "return True"),
    ("M19", "all_protected: PENDING/UNKNOWN count as protected",
     "row.protection is ProtectionState.VERIFIED for row",
     "row.protection is not ProtectionState.MISSING for row"),
    ("M20", "OutageEvent: drop kind type check",
     "if type(self.kind) is not OutageEventKind:", "if False:"),
    # calibration mutants: expected to be killed
    ("K01", "classify_boot: flip equality",
     "BootClass.PROCESS_RESTART if previous == current", "BootClass.PROCESS_RESTART if previous != current"),
    ("K02", "after evidence: > to >= on recovered_ms",
     "if self.recovered_ms is not None and moment > self.recovered_ms:",
     "if self.recovered_ms is not None and moment >= self.recovered_ms:"),
    ("K03", "after evidence: drop window containment",
     "if not self.window.contains(moment):\n                raise ValueError(\"positions_after",
     "if False:\n                raise ValueError(\"positions_after"),
    ("K04", "all_protected: None -> True",
     "        if self.positions_after is None:\n            return False",
     "        if self.positions_after is None:\n            return True"),
    ("K05", "recovered < protected check dropped",
     "if recovered is not None and protected is not None and recovered < protected:", "if False:"),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run() -> str:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SCRATCH)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-p", "no:randomly", TEST],
        cwd=WT, env=env, capture_output=True, text=True, check=False,
    )
    tail = (proc.stdout.strip().splitlines() or [""])[-1]
    return f"rc={proc.returncode} {tail}"


def main() -> None:
    original = (SRC / "outage_model.py").read_bytes()
    orig_hash = sha(original)
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    shutil.copytree(SRC, SCRATCH / "trader_domain", ignore=shutil.ignore_patterns("__pycache__"))
    lines = [f"original sha256 {orig_hash}"]
    # import-path proof: the scratch copy must be the one imported
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SCRATCH)
    probe = subprocess.run(
        [PY, "-c", "import trader_domain.outage_model as m; print(m.__file__)"],
        cwd=WT, env=env, capture_output=True, text=True, check=True,
    ).stdout.strip()
    lines.append(f"import path {probe}")
    assert Path(probe).resolve() == TARGET.resolve(), probe
    lines.append(f"BASELINE {run()}")
    text = original.decode("utf-8")
    for ident, what, old, new in MUTANTS:
        count = text.count(old)
        if count != 1:
            lines.append(f"{ident} SKIP occurrences={count} {what}")
            continue
        TARGET.write_bytes(text.replace(old, new).encode("utf-8"))
        result = run()
        killed = not result.startswith("rc=0")
        TARGET.write_bytes(original)
        assert sha(TARGET.read_bytes()) == orig_hash
        lines.append(f"{ident} {'KILLED' if killed else 'SURVIVED'} {what} :: {result}")
        print(lines[-1], flush=True)
    assert sha((SRC / "outage_model.py").read_bytes()) == orig_hash
    lines.append(f"restored byte-exact; worktree source sha256 {orig_hash} unchanged")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
