"""Gate-level verdicts of linux_gate.py mutants (review of L1; not part of the tree).

For each case: load the copy's scripts/linux_gate.py (optionally with one textual mutation) as a
fresh module, then run its real ``gate_main`` with Docker replaced by the RESULT LINES of the real
gate run .cache/linux-gate/L5/run-0002 (tools, pytest-A, pytest-B) and with the repository ledger
(optionally edited). Logs go to a temporary directory. The verdict printed is gate_main's exit code.

C:/Python314/python.exe -I .cache/review-linux/mut-l1l5/tools/gate_level.py
"""

import copy
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

TREE = Path("C:/Users/NSDAA/CRYPTO")
WORK = TREE / ".cache" / "review-linux" / "mut-l1l5" / "work"
RUN = TREE / ".cache" / "linux-gate" / "L5" / "run-0002"
GATE = WORK / "scripts" / "linux_gate.py"


def load(mutation: tuple[str, str] | None, name: str):
    text = GATE.read_text(encoding="utf-8")
    if mutation is not None:
        old, new = mutation
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    spec = importlib.util.spec_from_loader(name, loader=None, origin=str(GATE))
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(GATE)
    sys.modules[name] = module  # dataclasses need the module registered
    exec(compile(text, str(GATE), "exec"), module.__dict__)
    return module


def results(gate, extra_mypy: list[dict] | None = None) -> dict:
    found = {}
    for job in ("tools", "pytest-A", "pytest-B"):
        found[job] = gate.find_result((RUN / f"{job}.log").read_text("utf-8", errors="replace"))
    if extra_mypy:
        found = copy.deepcopy(found)
        found["tools"]["steps"]["mypy"]["errors"] += extra_mypy
    return found


def verdict(gate, ledger_doc: dict, run_results: dict, label: str = "L5") -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        ledger = root / "ledger.json"
        ledger.write_text(json.dumps(ledger_doc), encoding="utf-8")
        gate.LEDGER_PATH = ledger
        gate.LOG_ROOT = root / "logs"
        gate.ensure_image = lambda arch, **_: f"img-{arch}"
        gate._image_id = lambda _tag: "sha256:0"

        def run_parallel(jobs, run_dir):
            return {job: gate.ContainerOutcome(job, 0, run_dir / f"{job}.log", run_results[job])
                    for job in jobs}

        gate._run_parallel = run_parallel
        return gate.gate_main(label)


def main() -> int:
    ledger = json.loads((TREE / "scripts" / "linux_ledger.json").read_text(encoding="utf-8"))
    unowned = copy.deepcopy(ledger)
    unowned["pytest"][0]["owner"] = "UNOWNED"
    console_error = [{"file": "src/trader/admin/vault/console.py", "line": 80,
                      "code": "attr-defined", "message": "Statement is unreachable"}]
    cases = [
        ("original, real ledger", None, ledger, None),
        ("original, ledger row owner UNOWNED", None, unowned, None),
        ("G14 ledger problems dropped, owner UNOWNED",
         ("    findings = ledger_problems + findings", "    findings = [*findings]"), unowned, None),
        ("original, new mypy error same file/message other code", None, ledger, console_error),
        ("G11 mypy code ignored, same planted error",
         ("                and entry.code == error.code\n",
          "                and entry.code in {error.code, entry.code}\n"), ledger, console_error),
        ("G03 every failure recorded as leg A, real ledger",
         ('                observed.failures |= {(f["id"], f["kind"], leg) for f in report["failures"]}',
          '                observed.failures |= {(f["id"], f["kind"], "A") for f in report["failures"]}'),
         ledger, None),
    ]
    for index, (name, mutation, doc, extra) in enumerate(cases):
        gate = load(mutation, f"gate_case_{index}")
        code = verdict(gate, doc, results(gate, extra))
        print(f"### {name}: exit {code} ({'GREEN' if code == 0 else 'RED'})", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
