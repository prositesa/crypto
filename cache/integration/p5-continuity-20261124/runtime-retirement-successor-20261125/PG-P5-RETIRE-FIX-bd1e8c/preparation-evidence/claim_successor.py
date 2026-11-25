"""Publish only the expanded two-path author claim after prior sync terminal."""
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Successor claim cwd differs")
ended = json.loads((ROOT / ".cache/runtime-retirement-test-20261125/end-sync/result.json").read_text())
if "finished" not in ended:
    raise RuntimeError("Prior test worker sync still live")
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value
guard = module("retirement_successor_claim_guard", Path("C:/Users/NSDAA/CRYPTO/.cache/p5-closure-20261123/checked_git_evidence.py"))
commit = module("retirement_successor_claim_commit", Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py"))
HEAD = "83db567c7114f0ddf8d658543e190df3e8c0b139"
if guard.git(ROOT, "rev-parse", "HEAD") != HEAD or guard.git(ROOT, "status", "--porcelain"):
    raise RuntimeError("Preserve moved/dirty same worker")
if guard.git(ROOT, "remote", "get-url", "--push", "origin") != "https://github.com/prositesa/crypto.git":
    raise RuntimeError("Unexpected authorized remote")
handoff = ROOT / "docs/HANDOFF.md"
text = handoff.read_text(encoding="utf-8")
marker = "# HANDOFF: current work\n"
if text.count(marker) != 1:
    raise RuntimeError("Expected current board")
row = ("\n- **P5-RUNTIME-RETIREMENT-SUCCESSOR-AUTHOR-CLAIM-20261125:** Core Codex/session01a20925-03a8-7cf0-80ee-4278bf24faab/win-naji now solely owns ONLY src/trader/sys/service/paper_runtime.py terminal outcome.error physical join and tests/unit/service/test_native_paper_initial_state.py existing group-error cleanup match +own HF/ledger on SAME clean codex/p5-runtime-retirement-test-20261125. Root expanded ACKef32a68b binds exact successor0df0158e/runtime2d2c37d4/fixture2171ac39 after actual old328696 RED1/44.27s archiveb713b173: Writererror stored, reaped publisher, full close entered, pendingchild1/error not delivered/retirement not done. The later pytest9.1.1 cleanup mask remains preserved separately; match uses group.message only for BaseExceptionGroup, ordinary str/type/identity unchanged. Existing single RetainedJob._reaping owns physical pool join; full Protection/Source/loan joins and original error/debt stay. Old d9 test/all8 controls and Store/SystemJournal held; no old replay. Prior finalsync terminal0/up6416 with137865deletions REFUSED/other raw debt retained. Claim+new normal sync before exact adoption/current strict static/full officialPG; Root owns changed diagnostic/review/native, no author runtime/phase credit, all18 OPEN.\n")
handoff.write_text(text.replace(marker, marker + row, 1), encoding="utf-8", newline="\n")
commit.pipeline(ROOT, "docs: claim measured runtime retirement successor", ["docs/HANDOFF.md"], "HEAD:codex/p5-runtime-retirement-test-20261125", guard.runner, expected_head=HEAD)
print(json.dumps({"head": guard.git(ROOT, "rev-parse", "HEAD"), "status": guard.git(ROOT, "status", "--porcelain")}))
