"""Claim the next finite SAME-R11 producer before any source/test edit."""
import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCES = ["src/trader_domain/market_source.py", "src/trader/risk/market_source.py",
           "src/trader/admin/ctl/market_source.py", "src/trader/adapters/binance/market_client.py"]
TESTS = ["tests/unit/ctl/test_risk_instrument_source.py"]

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def pinned(name: str, digest: str) -> dict:
    path = HERE / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    assert sha(path.read_bytes()) == digest, name
    return json.loads(path.read_bytes())

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--publication", required=True, help="cache relative JSON path=sha256")
args = parser.parse_args()
api_sha = "2bdda6936106177eb073bc3f7ad6a44fcd176a69b650460560a7256f6e252325"
review_sha = "9cf5432a37a0833d077041807857a6f331a93bfc4d9910561e9aae5f31e04cb2"
api = pinned("risk-instrument-source-api.json", api_sha)
pinned("risk-instrument-source-implementation-review.json", review_sha)
assert sha((HERE / "risk-instrument-source-api.md").read_bytes()) == "a7728cdb903addca7666c27b4820e75bcc903110cee742e1e0dfb19d3620e38e"
assert api["source_paths"] == SOURCES
assert api["test_paths_proposed"] == ["NEW " + TESTS[0]]
publication_name, publication_sha = args.publication.rsplit("=", 1)
publication = pinned(publication_name, publication_sha)
assert publication["allExact"]
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
assert head.startswith("4a21c60c")
assert head == subprocess.check_output(["git", "rev-parse", "refs/remotes/origin/main"], cwd=ROOT, text=True).strip()
assert subprocess.check_output(["git", "-c", "core.fsmonitor=false", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT) == b""
root_proof = pinned("virtual-account-root-runtime-evidence.json", "7ba0e2e5c85a428fd393b7c71eaa2d4695f33a5e94447e7a89484d7a2f3ce1b9")
assert root_proof["legs"]["windows"]["passed"] == 342 and root_proof["legs"]["linux"]["passed"] == 379
tracked = sorted(name for name in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0") if name)
assert len(tracked) == 940
baseline = {}
for name in tracked:
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), name
    raw = path.read_bytes()
    baseline[name] = {"sha256": sha(raw), "bytes": len(raw)}
for name in SOURCES:
    assert baseline[name]["sha256"] == api["source_pins"][name]["sha256"]
assert not (ROOT / TESTS[0]).exists()
folder = HERE / "risk-instrument-root-baseline"
folder.mkdir(exist_ok=False)
for name in SOURCES:
    target = folder / "before" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((ROOT / name).read_bytes())
with (folder / "tracked-before.json").open("x", encoding="utf-8") as stream:
    json.dump(baseline, stream, indent=2)
    stream.write("\n")
hf = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before, old_updater = hf.read_bytes(), updater.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-virtual-account-runtime-result.json").read_bytes())
assert sha(old_updater) == prior["updater_sha256"]
(folder / "HANDOFF.before.md").write_bytes(before)
(folder / "update_memory.before.py").write_bytes(old_updater)
now = datetime.now(UTC).isoformat()
note = f"""- ACTIVE SAME R11 native risk-instrument source claim {now}; win-naji/main/Codex01a15413.
  Previous flat VirtualAccount committed/pushed {head[:8]}, normalSYNC0/no conflicts;
  Windows342/Linux379 finiteGREEN7ba0e2e5, first0caseINFRA028c retained. Exact
  selected publication {publication_name} {publication_sha[:12]} verified on main+
  sync-state incl SAME2 Claude memory and real raw/source/history evidence.
  NEW finite4existing source+1newtest claim; baseline940/new1 ->941 runtime inputs.
  Root owns domain/risk market_source.py; router_tests owns native bridge and
  actual existing market_client.py hook; recorder owns new native focused test.
  Final API2bdda693/peer9cf5432a source-read adopted only after this claim commit,
  normalSYNC and rootadoption. No product/test edits for this new source yet.
  Chosen actual fetch_instrument_risk stays one existing unsigned read/charge/
  parser/host-time observation. Distinct listing read remains separate; no DTO
  donation, extra meter/time probe, retry/rebase or corrected-UTC restamp.
  New bounded risk leaf on SAME _MarketRows/Root7, historical capture, actual
  client terminal/ops, explicit refresh-close before binding validation, sticky
  failure/cancel/STALE and bound-only constructor failfast. Capture ops once;
  final native held-slot validation after ALL controller copy/alloc OFFLOCK,
  immediately before old sameLock CAS; legacy Writer/families stay unchanged.
  NEXT rootadopt940baseline then exact4source/1test implementation+focused real
  controls/statics/source review/freeze/bothOS checks. Flat9/ledger economics/
  original parsers and public read signature remain exact. QualityUTC/config/
  guard/lifecycle/full69 incl18P/preludes/compiler/ENTRY/recheck/durability/fullR11
  gate+mutations remain unfinished. No routerdeploy/newLIVE authority. Continue
  until actual user cap; SAME shared notes/files, no provider lane/checkout.

"""
text = before.decode("utf-8").replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "ACTIVE R11 VirtualAccount finite5source/4test GREEN Windows342/Linux379; original0caseINFRA retained,940exact/7ba0e2e5. Ready commit/SYNC/publication then nativeinstrument4source claim. NoENTRY/fullR11acceptance."
new = "VirtualAccount4a21c60c PUBLISHED exact;342Win/379Linux finiteGREEN. ACTIVE SAME R11 nativeRiskInstrument4source/1newtest claim, no new implementation yet; sameRoot/noENTRY/fullR11acceptance."
assert text.count(old) == 1
text = text.replace(old, new, 1)
scope = {"utc": now, "same_R11_claim": True, "completed_genesis_head": head,
         "publication": {"path": publication_name, "sha256": publication_sha},
         "api_sha256": api_sha, "review_sha256": review_sha,
         "source_paths": SOURCES, "test_paths": TESTS, "new_paths": TESTS,
         "source_owners": {"root": SOURCES[:2], "router_tests": SOURCES[2:]},
         "test_owner": "recorder_review", "baseline_tracked": 940,
         "phase_acceptance": False}
with (HERE / "risk-instrument-claim-scope.json").open("x", encoding="utf-8") as stream:
    json.dump(scope, stream, indent=2)
    stream.write("\n")
updated = old_updater.decode("utf-8")
point = updated.index("CURRENT ")
updated = updated[:point] + "CURRENT " + now + " ACTIVE SAME R11 risk-instrument source claimed; no code yet.\n" + note + updated[point:]
assert hf.read_bytes() == before and updater.read_bytes() == old_updater
hf.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode("utf-8"))
updater.write_bytes(updated.encode("utf-8"))
print(json.dumps({"scope": "risk-instrument-claim-scope.json", "baseline": 940, "source": 4, "tests": 1, "new_paths": 1, "requires": "claim commit, normal sync, root adoption before edits"}))
