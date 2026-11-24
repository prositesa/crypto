"""Only the authorized TEST-FIRST source worker/claim, no product patch."""
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
OLD = Path(__file__).resolve().parents[2]
if OLD != Path.cwd().resolve():
    raise RuntimeError("Test worker bootstrap cwd differs")
NEW = OLD.parent / "runtime-retirement-test-20261125"
HEAD = "d9589a886ed72ed608646f548b5ecccdcfbe53ac"
BRANCH = "codex/p5-runtime-retirement-test-20261125"
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value
guard = module("retirement_test_git_guard", Path("C:/Users/NSDAA/CRYPTO/.cache/p5-closure-20261123/checked_git_evidence.py"))
commit = module("retirement_test_commit", Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py"))
if guard.git(OLD, "status", "--porcelain") or NEW.exists():
    raise RuntimeError("Preserve dirty/existing worker")
if guard.git(OLD, "remote", "get-url", "--push", "origin") != "https://github.com/prositesa/crypto.git":
    raise RuntimeError("Unexpected authorized remote")
guard.git(OLD, "worktree", "add", "-b", BRANCH, str(NEW), HEAD)
if guard.git(NEW, "rev-parse", "HEAD") != HEAD or guard.git(NEW, "status", "--porcelain"):
    raise RuntimeError("New test source identity not exact/clean")
handoff = NEW / "docs/HANDOFF.md"
text = handoff.read_text(encoding="utf-8")
marker = "# HANDOFF: current work\n"
if text.count(marker) != 1:
    raise RuntimeError("Expected current board")
row = ("\n- **P5-RUNTIME-RETIREMENT-TEST-FIRST-AUTHOR-CLAIM-20261125:** Core Codex/session01a20925-03a8-7cf0-80ee-4278bf24faab/win-naji sole test lease ONLY tests/unit/service/test_native_paper_protection.py +own HF/ledger on isolated codex/p5-runtime-retirement-test-20261125 from Rootd9589a (all product/observer984f held). Root TEST-ONLY SOURCE ACK binds CACHE testd9db86dd/patch0dae1c62/contracts d1412678: real pending protection child/Runtime/Writer, original error, gated actual finally, full close/borrow held; failure-only cleanup releases all gates then cancels ONLY pending entries whose borrower is this exact caller, preserving siblings/debt and original RED. Actual audited functional setup/HTTP constructor waits30s are test-only; production defaults, genuine5s6s consumer and funding age3s held. Claim+normal sync precede source adoption/current static/full frozenPG; Root alone runs ONE old-product bounded diagnostic. Runtime product69eceb85 stays CACHE ONLY until actual old RED/later ACK. No author runtime/native/Store edit/phase credit; all18 OPEN.\n")
handoff.write_text(text.replace(marker, marker + row, 1), encoding="utf-8", newline="\n")
commit.pipeline(NEW, "docs: claim test-first runtime retirement control", ["docs/HANDOFF.md"], "HEAD:" + BRANCH, guard.runner, expected_head=HEAD)
print(json.dumps({"worker": str(NEW), "branch": BRANCH, "claim": guard.git(NEW, "rev-parse", "HEAD")}))
