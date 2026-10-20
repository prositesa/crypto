"""Record the next finite portion of SAME active R11 before product edits."""
import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCES = [
    "src/trader_domain/virtual_account.py",
    "src/trader/risk/virtual_account.py",
    "src/trader/risk/memory_store.py",
    "src/trader/admin/ctl/clock_service.py",
    "src/trader/admin/ctl/virtual_account.py",
]
TESTS = [
    "tests/unit/risk/test_virtual_account.py",
    "tests/unit/risk/test_owned_account_source.py",
    "tests/unit/ctl/test_virtual_account_wiring.py",
    "tests/unit/ctl/virtual_account_support.py",
]

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--api-sha", required=True)
parser.add_argument("--review-sha", required=True)
args = parser.parse_args()
api_path = HERE / "virtual-account-genesis-api.json"
review_path = HERE / "virtual-account-genesis-independent-review.json"
assert sha(api_path.read_bytes()) == args.api_sha
assert sha(review_path.read_bytes()) == args.review_sha
api = json.loads(api_path.read_bytes())
assert sha((HERE / "virtual-account-genesis-api.md").read_bytes()) == api["markdown"]["sha256"]
assert {x["path"] for x in api["proposed_source_ownership"]} == set(SOURCES)
publication = HERE / "market-source-95d88a46-publication.json"
assert sha(publication.read_bytes()) == "2993f0274309ae081a127b34b5361a4b1e7d5f6b38bdd3bc136bcd02efb04aa3"
assert json.loads(publication.read_bytes())["allExact"]
assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip() == "95d88a46ecf20a4699215f9bb83ce5f00f5bb4a9"
assert subprocess.check_output(["git", "-c", "core.fsmonitor=false", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT) == b""
tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
tracked = sorted(p for p in tracked if p)
assert len(tracked) == 933
baseline = {}
for name in tracked:
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    baseline[name] = {"sha256": sha(path.read_bytes()), "bytes": path.stat().st_size}
new = [p for p in SOURCES + TESTS if p not in baseline]
assert len(new) == 7 and all(not (ROOT / p).exists() for p in new)
folder = HERE / "virtual-account-root-baseline"
folder.mkdir(exist_ok=False)
for name in SOURCES:
    if name in baseline:
        target = folder / "before" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
with (folder / "tracked-before.json").open("x", encoding="utf-8") as stream:
    json.dump(baseline, stream, indent=2)
    stream.write("\n")
handoff = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before, before_updater = handoff.read_bytes(), updater.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-market-source-runtime-result.json").read_bytes())
assert sha(before_updater) == prior["updater_sha256"]
(folder / "HANDOFF.before.md").write_bytes(before)
(folder / "update_memory.before.py").write_bytes(before_updater)
now = datetime.now(UTC).isoformat()
note = f"""- ACTIVE SAME R11 flat VirtualAccount genesis claim {now}; win-naji/main/Codex01a15413.
  Previous nativeMarketSource prerequisite committed/published95d88a46. NormalSYNC0,
  no conflicts; actual223/223 explicit paths EXACT on main+sync-state incl SAME2
  Claude memory files, code, original REDs/raw reports and history; proof2993f027.
  NEW finite claim5source/4test,7new paths; baseline933 currenttracked allclean.
  Root owns L0 virtual_account.py +memory_store.py; router_tests owns app/admin
  virtual_account.py +clock_service.py; recorder owns3newtestmodules+support.
  API {args.api_sha[:12]} /peer {args.review_sha[:12]} source-read adopted for implementation
  only after this claim commit/normalSYNC/rootadopt. No product edit/pytest yet.
  Actual isolated baseline constructor probe RED: reentry raised TypeError AFTER
  replacing Root/lock/admissions and clearing a genuine owned invalidation. All933
  product inputs stayed exact; first wrong-interpreter startup INFRA also retained.
  Actual native build_settings selects existing capital/version; pending_virtual=()
  keeps old generic constructor refusal, precreates admission, and one owned real
  clock-bracketed CAS seeds both account projections +aggregate/venue RiskStates.
  Use _Book.virtual and preserveRoot7. Failfast reinitialization guard BEFORE any
  constructor work fixes actual root-reset-before-owner-rejection hazard. Existing
  audit head/records/economic math stay; initialbookrevision advances once.
  Public config/receipt DTOs are scenario/inspection values, not authenticated
  loader/history/ENTRY authority. Flat capital once in BINANCE_USDM/USDT, no USDC/
  coin funding. Reads/duplicates never restamp or mint; full native A/H1 once.
  Guard facts, static books/events/settlement/flows/day/rest/HWM transitions remain
  unsupported. Actual R12 CLI/current account/control/guard/all69/preludes/temporal/
  mandatoryENTRY/recheck/durability/fullR11gate+mutations remain incomplete.
  NEXT implement these exact paths, preserve old finance/clock code and meaningful
  focused controls; static/source/peer review, fresh finitefreeze and bothOS tests.
  No routerdeploy/newLIVE permission. Keep continuing until actual user cap.

"""
text = before.decode("utf-8").replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "NATIVEMarketSource15source/17test implemented/sourceclosed; originalWindows818PASS4FAIL/Linux2891PASS4FAIL preserved, narrow3modules148PASS/OS after3testrepairs,933exact/rootee8, finitejoined822Win/2895Linuxcoverage; noENTRY/fullR11acceptance."
new_status = "NativeMarketSource95d88a46 PUBLISHED223/223exact; originalREDs+148PASS/OS repairs preserved. ACTIVE flatVirtualAccount5source/4newtest claim, nativeconfig+pendingbook+ownedclockgenesis onSAMEbook/root, noimplementationyet/noENTRY/fullR11acceptance."
assert text.count(old) == 1
text = text.replace(old, new_status, 1)
scope = {"utc": now, "api_sha256": args.api_sha, "review_sha256": args.review_sha,
         "source_paths": SOURCES, "test_paths": TESTS, "new_paths": new,
         "source_owners": {"root": [SOURCES[0], SOURCES[2]], "router_tests": [SOURCES[1], SOURCES[3], SOURCES[4]]},
         "test_owner": "recorder_review", "baseline_tracked": 933,
         "same_R11_claim": True, "phase_acceptance": False}
with (HERE / "virtual-account-claim-scope.json").open("x", encoding="utf-8") as stream:
    json.dump(scope, stream, indent=2)
    stream.write("\n")
assert handoff.read_bytes() == before and updater.read_bytes() == before_updater
handoff.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode("utf-8"))
updater_text = before_updater.decode("utf-8")
point = updater_text.index("CURRENT ")
updater.write_bytes((updater_text[:point] + "CURRENT " + now + " ACTIVE SAME R11 VirtualAccount genesis; source scope claimed.\n" + note + updater_text[point:]).encode("utf-8"))
print(json.dumps({"claim": "virtual-account-claim-scope.json", "baseline": 933, "source": 5, "tests": 4, "new_paths": 7, "requires": "claim commit, normal sync, root adopt before product edits"}))
