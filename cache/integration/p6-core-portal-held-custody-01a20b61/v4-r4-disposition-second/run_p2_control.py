"""Original Linux DIAG of fixed or genuine semantic-regression subject; same two tests."""
import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
SOURCE = C / ".claude/worktrees/p6-core-portal-host-import-01a20b61"
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
parser = argparse.ArgumentParser()
parser.add_argument("--kind", choices=("fixed", "mutant"), required=True)
kind = parser.parse_args().kind
label = "DIAG-P6-R4-P2-" + kind.upper() + "-6648-X86-20261125"
spec = importlib.util.spec_from_file_location("p6_r4_control_original_q", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
before = q.receipt.ident(SOURCE)
assert before["head"] == HEAD and not before["status_porcelain"]
output = A / ("linux-controls-" + kind)
output.mkdir(exist_ok=False)
parent = C / ".cache/integration/frozen"
frozen = parent / label
assert not q.receipt.present(frozen)
q.receipt.git(C, "worktree", "add", "--detach", str(frozen), HEAD)
fixture = frozen / ".cache/p6-custody-workflow"
fixture.mkdir(parents=True, exist_ok=False)
subject = A / ("native_disposition.py" if kind == "fixed" else "NEVER-MERGE-mutant/native_disposition_mutant.py")
sources = {"p2_selfcheck.py": A / "p2_selfcheck.py", "subject.py": subject}
pins = {}
for name, source in sources.items():
    raw = source.read_bytes()
    (fixture / name).write_bytes(raw)
    pins[name] = hashlib.sha256(raw).hexdigest()
actual = q.receipt.ident(frozen)
assert actual["head"] == HEAD and actual["detached"] and not actual["status_porcelain"]
args = ["run", "--label", label, "--", "/opt/venv/bin/python", "-I", "-B", "/src/.cache/p6-custody-workflow/p2_selfcheck.py", "--subject", "/src/.cache/p6-custody-workflow/subject.py"]
q.receipt.write_json(output / "COMMAND.json", {"label": label, "head": HEAD, "kind": kind, "source": str(SOURCE), "frozen": str(frozen), "before": actual, "argv": [str(sys.executable), "-I", "scripts/linux_gate.py", *args], "explicit_workflow_CACHE_files": pins, "canonical_source_files": {n: str(p) for n, p in sources.items()}, "scope": "TWO_ACTUAL_FD_P2_CAUSAL_CONTROLS_NOT_ROOT_PROFILE_OR_PRODUCT", "tracked_source_delta": []})
code, receipt = q.receipt.run_receipted(frozen, label, args, diagnostic=True, expected=actual)
q.receipt.write_json(output / "RESULT.json", {"head": HEAD, "kind": kind, "label": label, "exit": code, "receipt": receipt, "workflow_only": True, "native_or_phase": False})
print(json.dumps({"label": label, "kind": kind, "exit": code, "identity": receipt["identity"], "workflow_only": True}))
raise SystemExit(code)
