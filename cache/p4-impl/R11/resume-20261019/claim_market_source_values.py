"""Claim one complete native market-value/control cut only after reviewed design and publication."""
import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
for name in ("api", "md", "plan", "peer"):
    parser.add_argument("--" + name + "-hash", required=True)
args = parser.parse_args()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*parts):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *parts], cwd=ROOT).decode().strip()


previous = "b8f56e197c31c2ea59dd40ce01ce2edd9590ce23"
assert git("rev-parse", "HEAD") == git("rev-parse", "refs/remotes/origin/main") == previous
assert git("branch", "--show-current") == "main"
assert not git("status", "--porcelain", "--untracked-files=all")
publication = json.loads((HERE / "runtime-clock-hooks-b8f56e19-publication.json").read_bytes())
assert publication["allExact"] and publication["count"] == len(publication["objects"]) == 122
assert publication["referenceHeads"]["main"] == previous
designs = {"api": "market-source-native-api.json", "md": "market-source-native-api.md",
           "plan": "market-source-test-migration-plan.json", "peer": "market-source-native-independent-review.json"}
for name, filename in designs.items():
    assert sha((HERE / filename).read_bytes()) == getattr(args, name + "_hash"), filename
api = json.loads((HERE / designs["api"]).read_bytes())
plan = json.loads((HERE / designs["plan"]).read_bytes())
for group in (api["hook27_pins"], api["source_pins"]):
    for path, row in group.items():
        assert sha((ROOT / path).read_bytes()) == row["sha256"], path
assert plan["read_pins"][designs["api"]]["sha256"] == args.api_hash
assert plan["read_pins"][designs["md"]]["sha256"] == args.md_hash
sources = [name.removeprefix("NEW ") for name in api["exact_proposed_source_paths"]]
assert len(sources) == len(set(sources)) == 15
root_sources = ["src/trader_domain/market_source.py", "src/trader/risk/market_source.py",
                "src/trader/risk/memory_store.py"]
assert set(root_sources) <= set(sources)
router_sources = [name for name in sources if name not in root_sources]
ownership = plan["proposed_tracked_test_ownership"]
for row in ownership["existing"]:
    assert sha((ROOT / row["path"]).read_bytes()) == row["sha256"]
tests = [row["path"] for row in ownership["existing"]]
tests += [ownership["new_shared_native_fixture"]["path"], *ownership["new_test_modules"]]
assert len(tests) == len(set(tests)) == ownership["total_paths"] == 16
new_sources = {name.removeprefix("NEW ") for name in api["exact_proposed_source_paths"] if name.startswith("NEW ")}
new_tests = {ownership["new_shared_native_fixture"]["path"], *ownership["new_test_modules"]}
assert len(new_sources) == 3 and len(new_tests) == 4
assert all(not (ROOT / name).exists() for name in new_sources | new_tests)
assert all((ROOT / name).is_file() for name in (set(sources) - new_sources) | (set(tests) - new_tests))
now = datetime.now(UTC).isoformat()
note = f"""- CLAIM {now}, SAME win-naji/main/Codex session01a15413; R11 ACTIVE.
  Clockhook checkpointb8f56e19+normalSYNC COMPLETE; selective122/122 EXACT in
  bounded64+58 batches at mainb8f56e19/sync-state6aca7ede. ActualLinux original
  3459PASS1packagingFAIL+targeted1PASS/unique3460 covered; originalWindows
  2779PASS83CAFAIL remainRED; exact83 LinuxPASS, no successfulcases repeated.
  Source11/test16 frozen and shared SAME2Claude notes already published.
  NEXT coherent native market-values/control slice API{args.api_hash[:8]}/
  MD{args.md_hash[:8]}, testplan{args.plan_hash[:8]}, independentdesign
  {args.peer_hash[:8]} FULLroot read; NO code authorized until thisclaimcommit+
  normalSYNC and actual rootadoption/baseline. SAME task, no lane/branch/worktree.

  EXACT source ownership: root owns these3:
""" + "".join("    " + name + "\n" for name in root_sources) + "  router_tests owns these12:\n" + "".join("    " + name + "\n" for name in router_sources) + "  recorder_review owns these16 test paths:\n" + "".join("    " + name + "\n" for name in tests) + """  venues_review independent source/test/cache read; root HF/SAME memory/Git/
  sync/actual focused verification. All other product/test paths FROZEN.

  One required native writer + read capture on EXISTING bundle.repository;
  actual full listing/schedule/instrument/link/book/proof/closed-series/quality
  originals with strict copies/structural sharing outside SAME publication Lock.
  Positive wholeRootCAS, no hidden rebase. Known closures latestRoot BEFORE
  fallible local work; actual native operation/completion guards prevent
  reentrant selectors laundering still-old favorable closed-family values.
  Failure/cancel never converts cleanup into completion. No caller token/flag/
  provider/DTO/sequence/hash can substitute for fixed native producer lineage.
  Quality begin closes BEFORE callbacks; private actual candidate/nativeCAS
  precedes local swap. Legacy localASSOCIATED and nativeSTALE remain distinct.
  Constructor-owned nullable candles: ABSENT/DIAGNOSTIC_ONLY bind honestly;
  exact native Store/Keeper/retained handler checks only on NATIVE path.
  Generic donors stay diagnostics; public source/handler replacements close
  before mirrors and may restore only actual original completed native source.
  Original quality correctedUTC remainsNone, REST HOST_UTC_UNMAPPED; no restamp
  or new financial ENTRY profile. Existing duplicate-first, genuine reductions,
  H1/cash/economics and historical audit bytes stay unchanged. Full69+P/account/
  commonvirtualledger/preludes/compiler/actualENTRY/recheck/durability/fullR11
  gate+mutations/countversioncompat and entry/Vault/WindowsCA debt remain.
  No new router deploy/health; syncreachable5drift. Useruntilactualcap ACTIVE.

"""
hf = ROOT / "docs/HANDOFF.md"
before = hf.read_bytes()
text = before.decode()
nl = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "NEXTcompleteMarketSourceFrame/nativeproducerownership; fullENTRYauthoritystillmissing."
new = "CLAIMnativeMarketSource15source/16test afterclaimSYNC+rootadopt API" + args.api_hash[:8] + "; fixedproducercompleted-op guards/first-close quality/nullablecandles, noENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
up = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
ub = up.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-runtime-clock-hooks-result.json").read_bytes())
assert sha(ub) == prior["updater_sha256"]
with (HERE / "market-source-native-history/update-memory-before-market-source-claim.py").open("xb") as stream:
    stream.write(ub)
ut = ub.decode()
at = ut.index("CURRENT ")
memory = f"CURRENT {now} supersedes olderstatus. SAME R11/claim/Claude memory.\n" + note.split("\n", 1)[1] + "\n"
assert hf.read_bytes() == before and up.read_bytes() == ub
scope = {"utc": now, "api_sha256": args.api_hash, "md_sha256": args.md_hash,
         "plan_sha256": args.plan_hash, "peer_sha256": args.peer_hash,
         "source_paths": sources, "test_paths": tests, "new_paths": sorted(new_sources | new_tests),
         "source_owners": {"root": root_sources, "router_tests": router_sources}}
with (HERE / "market-source-claim-scope.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(scope, stream, indent=2)
    stream.write("\n")
hf.write_bytes(plain.replace("\n", nl).encode())
up.write_bytes((ut[:at] + memory + ut[at:]).encode())
print("Existing board claimed15sources/16tests; all code awaits claimcommit,normalSYNC,rootadoption")
