"""Claim the one bounded actual clock-hook migration on the existing board."""
import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
for name in ("api", "md", "plan", "peer"):
    parser.add_argument("--" + name + "-hash", required=True)
args = parser.parse_args()
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def git(*parts):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *parts], cwd=ROOT,
                          capture_output=True, check=True, timeout=30).stdout
assert git("rev-parse", "HEAD").decode().strip() == "d31b790273469343394afd68949e58494f094666"
assert git("branch", "--show-current").strip() == b"main"
assert not git("status", "--porcelain", "--untracked-files=all").strip()
paths = {"api": "runtime-clock-hooks-api.json", "md": "runtime-clock-hooks-api.md",
         "plan": "runtime-clock-hooks-test-migration-plan.json",
         "peer": "runtime-clock-hooks-independent-review.json"}
for key, name in paths.items():
    assert sha((HERE / name).read_bytes()) == getattr(args, key + "_hash"), name
api = json.loads((HERE / paths["api"]).read_bytes())
assert len(api["actual_source_ownership"]) == 11 and len(api["source_pins"]) == 30
for name, row in api["source_pins"].items():
    assert sha((ROOT / name).read_bytes()) == row["sha256"], name
pub = json.loads((HERE / "runtime-clock-d31b7902-publication.json").read_bytes())
assert pub["allExact"] and len(pub["objects"]) == 64
sources = [row["path"] for row in api["actual_source_ownership"]]
tests = ["tests/unit/binance_read/rig.py", "tests/unit/binance_read/test_warm_clock_probes.py",
         "tests/unit/binance_read/test_loopback_faults.py", "tests/contract/transport/test_session_clock.py",
         "tests/unit/binance_market/rest_support.py", "tests/unit/binance_market/test_shared_budgets.py",
         "tests/unit/binance_market/test_exchange_now.py", "tests/unit/marketdata/hubrig.py",
         "tests/unit/marketdata/test_clock_sync.py", "tests/unit/marketdata/test_hub_candles.py",
         "tests/unit/marketdata/test_hub_api.py", "tests/integration/marketdata/replay.py",
         "tests/unit/ctl/test_real_wiring.py", "tests/unit/ctl/test_market_real_wiring.py",
         "tests/unit/marketdata/owned_clock_support.py", "tests/unit/ctl/test_clock_hooks.py"]
assert len(tests) == len(set(tests)) == 16
plan = json.loads((HERE / paths["plan"]).read_bytes())
assert plan["proposed_exact_tracked_test_ownership"] == tests
assert plan["api"]["json"]["sha256"] == args.api_hash
assert plan["api"]["md"]["sha256"] == args.md_hash
for name, row in plan["read_pins"].items():
    assert sha((ROOT / name).read_bytes()) == row["sha256"], name
assert all((ROOT / name).is_file() for name in tests[:-2])
assert all(not (ROOT / name).exists() for name in tests[-2:])
now = datetime.now(UTC).isoformat()
note = f"""- CLAIM {now}, SAME win-naji/main/Codex session01a15413; R11 ACTIVE.
  Additive clock bundled31b7902 committed+normalSYNC, selective64/64 EXACT
  main d31b7902 / sync-state8a6d93fb includes SAME2Claude notes and actual93Win/
  98Linux evidence. No test repetition or router deployment since that checkpoint.
  NEXT one actual clock-hook migration, API{args.api_hash[:8]}/MD{args.md_hash[:8]},
  testplan{args.plan_hash[:8]}, independentreview{args.peer_hash[:8]} FULLroot read.
  Source pins30 exact. Original364c/7452/5309 pairs preserved before amendments.

  EXACT OWNERSHIP only AFTER THIS CLAIM COMMIT+normalSYNC and rootadoption:
  router_tests owns these11 existing sources, all other source paths FROZEN:
""" + "".join("    " + name + "\n" for name in sources) + """  recorder_review owns these16 test paths only (last2 NEW):
""" + "".join("    " + name + "\n" for name in tests) + """  venues_review independent source/test/cache read; rootHF/SAME memory/Git/sync/
  focused checks. Existing test_clock_service.py unchanged; affected regression
  may execute it. No raw sample/provider donation or fake owned round for races.
  One native service/read facade/client handler and prebuilt meter/window across
  actual adapter/ClockSync/Hub/admin. Native stored identity guards, explicit
  nullable credentials factory; L0 only in consumers/no reverse admin import.
  Preserve config.clock_policy old runtime authority: validate BOTH ORIGINAL
  full read settings/nestedpolicy and configpolicy before effective replacement,
  before either transport factory; valid different policies use config.
  Native quantization minimum500000ns measured honestly; historical1ns only
  explicitly untrusted readonly arithmetic-unit reader, never runtime authority.
  STALE separate counter, actual installs only, existing5..60s backoff; new single
  stale completion anchor, mixed installed+stale no successful-round timestamp.
  Owner clock invalidation after successful store control but BEFORE epoch/
  restart/mono/mirrors; changed-epoch control likewise. _after mirrors only,
  no token/flag, no rollback and no combined atomic all-source claim. Preserve
  physical-error anchors, native floors/signing/read order and standalone close.

  No implementation/check executed for this claim. Root must first snapshot
  all924 tracked files and exact source/test originals after claim sync. Focused
  changed-source/affected-runtime/architecture checks after source+test freeze;
  unchanged69clock/StageA/purecash catalogues not repeated routinely. Full source
  governing root/quality correctedUTC/full69incl18P/preludes/commonvirtualledger/
  compiler/engine/currentENTRY/recheck/durability/fullR11gate+mutations and count
  version compatibility debt remain. Same task/checkout/main/Claude memory;
  useruntilactualcap ACTIVE, no lane/branch/pause/routine permission.

"""
hf = ROOT / "docs/HANDOFF.md"
before = hf.read_bytes()
txt = before.decode()
nl = "\r\n" if "\r\n" in txt else "\n"
plain = txt.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "ALL3newpathsFROZEN; NEXT actualfullhook finiteAPI/migration, currentoldwriterhookclosure/ENTRYauthoritystillmissing."
new = "CLAIMactualclockhooks router11sources/recorder16testpaths ONLY afterclaimSYNC+rootadoption; API" + args.api_hash[:8] + "; oldsemanticnegatives/realCAS/ownerfirst/configpolicy retained; fullENTRYauthoritystillmissing."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
up = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
ub = up.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-runtime-clock-bootstrap-result.json").read_bytes())
assert sha(ub) == prior["updater_sha256"]
hist = HERE / "runtime-clock-hooks-history"
hist.mkdir(exist_ok=True)
with (hist / "update-memory-before-hooks-claim.py").open("xb") as stream:
    stream.write(ub)
ut = ub.decode()
at = ut.index("CURRENT ")
memory = f"CURRENT {now} supersedes olderstatus. SAME R11/claim/Claude memory.\n" + note.split("\n", 1)[1] + "\n"
assert hf.read_bytes() == before and up.read_bytes() == ub
hf.write_bytes(plain.replace("\n", nl).encode())
up.write_bytes((ut[:at] + memory + ut[at:]).encode())
scope = {"utc": now, "source_paths": sources, "test_paths": tests,
         "api_sha256": args.api_hash, "md_sha256": args.md_hash,
         "plan_sha256": args.plan_hash, "peer_sha256": args.peer_hash}
with (HERE / "runtime-clock-hooks-claim-scope.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(scope, stream, indent=2)
    stream.write("\n")
print("Existing board claimed11source/16test; code awaits commit, normalSYNC and rootadoption")
