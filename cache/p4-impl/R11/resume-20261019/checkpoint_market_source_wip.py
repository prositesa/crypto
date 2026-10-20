"""Save active implementation progress in existing HANDOFF and shared Claude notes."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
hf = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
prior = json.loads((HERE / "shared-memory-inplace-market-source-claim.json").read_bytes())
old_updater = updater.read_bytes()
assert hashlib.sha256(old_updater).hexdigest() == prior["updater_sha256"]
before = hf.read_bytes()
text = before.decode().replace("\r\n", "\n")
now = datetime.now(UTC).isoformat()
note = f"""- ACTIVE implementation checkpoint {now}; SAME win-naji/main/Codex01a15413.
  Claim1b57636c+normalSYNC COMPLETE0conflicts, actual rootadoption926tracked,
 24old snapshots/7new paths; API4d7ea915/765a1c0f, plan2211cb8d,
 independentreviewe6e829d5. Exact15source/16test ownership above remains.
 Root3 actual drafts IMPLEMENTED, latest Ruff/format/normalstrictmypy3PASS
 market-source-root-statics-6b037a2d (3source snapshots). Initial REDs retained.
 Memory28d04be6 independently entire oldASTexact after only8 declared market
 import/field/controller/getter/4carry additions; financial finalCAS unchanged.
 L094e2b96e: strict original fields, model reconstruction fidelity, fixed actual
 per-key operations/one-shot cells, global actual begin revision/active guard,
 ended abort no-op. Same-root controller initial second-copy guard now present;
 bridge actual first-copy guard also required. Public capture is history only.
 Private fence index refined from c2af to genuine global/prefix/exact scopes:
 latest native cause/state/private order per scope, older broad cannot heal
 explicit row; later exact repair heals only its own old ancestors. Offlock
 compaction/reuse avoids per-tick/per-successful-pass history growth. Latest
 close remains bounded shell/node; identical-head cause coalesces with newRoot/
 governing for ABA. Arbitrary all-failed/interleaved backlog remains a limit.
 All12 producer/admin first syntax sources and all16 test first syntax bytes
 are preserved in market-source-source-history/first-syntax-valid and
 market-source-test-history/first-syntax-valid. Source first Ruff283/mypy14
 and test first Ruff35/format14/mypy29 are ACTUAL RED, retained, repair WIP.
 Router author repairs root/peer source-read issues: exact terminal callsites/
 crosslinks, removed-listing ghost rows, standby vs actual current BOOK/link,
 accepted PROOF versus queued/noncurrent work, actual book receipt distinct
 from verification time, coarse candle updates, PROOF host/key namespace,
 schedule read metadata versus governing fields. Source-read findings are NOT
 fabricated executedRED. Tests target genuine fixed terminals and real finance/
 clock/source races; exact duplicate/real minimal reduction remain unchanged.
 NEXT finish coherent repaired12source/16test statics and independentreview,
 root full read/current15+16 freeze/all933 inventory, then FIRST meaningful
 Linux and supportedWindows focused runtime. No functional test run yet for
 this new slice. Prepared runners are cache-only/unreviewed: Linux98selectors/
95modules/124pins, Windows23modules/50pins, one explicit prior Proactor debt;
 known old entry/Vault/WindowsCA debt remains. No source/runtime acceptance.
 Root preliminary8b688d0a covers prior c2af index, NOT final hierarchical delta;
 finalreview pending. Existing common account/preludes/69/compiler/ENTRY/recheck/
 durability/fullR11/mutations/countcompatibility remain unfinished. No deploy.
 User says continue until actual cap: ACTIVE, this saves work and does not pause.

"""
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "CLAIMnativeMarketSource15source/16test afterclaimSYNC+rootadopt API4d7ea915; fixedproducercompleted-op guards/first-close quality/nullablecandles, noENTRYauthority."
new = "ACTIVEnativeMarketSource15source/16test claimSYNC1b57636c+rootadoptDONE; root3statics3PASS, source12/test16firstREDrepairWIP, hierarchicalfences, nofunctionalrun/noENTRYauthority."
assert text.count(old) == 1
text = text.replace(old, new, 1)
ut = old_updater.decode()
point = ut.index("CURRENT ")
memory = "CURRENT " + now + " ACTIVE implementation; supersedes older status.\n" + note.split("\n", 1)[1] + "\n"
assert hf.read_bytes() == before and updater.read_bytes() == old_updater
with (HERE / "market-source-native-history/update-memory-before-market-source-wip.py").open("xb") as stream:
    stream.write(old_updater)
hf.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode())
updater.write_bytes((ut[:point] + memory + ut[point:]).encode())
print("Updated existing HANDOFF/board and existing updater; active WIP, no pause or runtime credit")
