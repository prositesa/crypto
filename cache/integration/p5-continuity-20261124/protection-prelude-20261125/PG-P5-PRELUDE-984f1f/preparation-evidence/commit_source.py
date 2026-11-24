"""Publish only the exact leased observer with same-commit evidence/lesson."""
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Commit helper cwd differs")
TASK = Path(__file__).resolve().parent
results = json.loads((TASK / "static-actual-01/results.json").read_text())
if any(results[name] != 0 for name in ("ruff", "format-check", "mypy")):
    raise RuntimeError("Actual source static is not GREEN")
handoff = ROOT / "docs/HANDOFF.md"
body = handoff.read_text(encoding="utf-8")
old = "Direct static/fullPG pending; no author runtime/native."
if body.count(old) != 1:
    raise RuntimeError("Expected one owned source receipt anchor")
handoff.write_text(body.replace(old, "Actual AST/Ruff/stdin-format/strictMypy1 GREEN0; full frozen officialPG pending; no author runtime/native.", 1), encoding="utf-8", newline="\n")
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value
guard = module("prelude_source_git_guard", Path("C:/Users/NSDAA/CRYPTO/.cache/p5-closure-20261123/checked_git_evidence.py"))
commit = module("prelude_source_checked_commit", Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py"))
for mode in ("--push",):
    if guard.git(ROOT, "remote", "get-url", mode, "origin") != "https://github.com/prositesa/crypto.git":
        raise RuntimeError("Unexpected authorized remote")
commit.pipeline(ROOT, "test: measure bounded protection prelude and decoder work", ["tests/unit/service/test_native_paper_fill_protection.py", "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"], "HEAD:codex/p5-protection-prelude-20261125", guard.runner, expected_head="9763e49bf93198226943050f035589eeeede1780", preflight=TASK / "source_guard.py")
print(json.dumps({"head": guard.git(ROOT, "rev-parse", "HEAD"), "status": guard.git(ROOT, "status", "--porcelain")}))
