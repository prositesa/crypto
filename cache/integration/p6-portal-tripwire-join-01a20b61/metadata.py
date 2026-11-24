"""Publish exact static-only adoption evidence with its measured lesson."""

import hashlib
import json
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
static = json.loads((ROOT / "static-first/results.json").read_text(encoding="utf-8"))
if any(row["exit"] != 0 for row in static["reports"]):
    raise RuntimeError("Actual static proof is not GREEN")
if hashlib.sha256((REPO / "tests/architecture/test_tripwires.py").read_bytes()).hexdigest() != static["source_sha256"]:
    raise RuntimeError("Source changed after static checks")
handoff = REPO / "docs/HANDOFF.md"
before = handoff.read_bytes()
lines = before.splitlines(keepends=True)
matched = [index for index, line in enumerate(lines) if line.startswith(b"- **P6-PORTAL-TRIPWIRE-JOIN-CLAIM01a20b61-20261124:")]
if len(matched) != 1:
    raise RuntimeError("Preserve docs: expected one exact owned claim row")
newline = b"\r\n" if b"\r\n" in before else b"\n"
row = b"- **P6-PORTAL-TRIPWIRE-JOIN01a20b61-20261124:** Codex01a20b61 / p6_trade_server_controls / win-naji adopted only released full patchf911325c under main ACK143dccebcb after claim18a31b5fa9 and normal sync attempt (LOCK_HELD by live watcher; preserved). Actual test SHA216b1512: seven Portal declarations updated/seven added/183 existing declarations physically byte-held, none retired; scope_portal.py SHA415a6806 unchanged. Private owned-index forward/reverse application recovers original bab0291d Git blob exactly; only test_tripwires changed outside this HANDOFF/ledger. Actual Ruff/format/strictMypy1 GREEN. Canonical before/adoption/static/preflight proofs .cache/integration/p6-portal-tripwire-join-01a20b61. The six already divergent P5-prefix declarations predate this delta and remain byte-held here; final ordinary union must retain current P5 counterparts. Official x86 architecture affected/causal plan next; Docker0/native0 until Root grants capacity, runtime UNRUN. No Core/Dash/bootstrap/gate source change or full Phase6/default/release acceptance."
lines[matched[0]] = row + newline
new_handoff = b"".join(lines)
ledger = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger.read_bytes()
entry = b"\n### Phase6 released Portal tripwire transfer (2026-11-24)\n\nCurrent Portal16732 had real HTTPS/market-relay/Trade consumers while its shared architecture test still held the earlier grant contexts. The released complete f911325c packet was applied as exact hunks after claim18a31b5fa9 and the normal sync attempt, not as a stale whole-file replacement. Before f66aed97 to actual after216b1512 changes only seven Portal declarations and adds seven;183 existing declarations and scope_portal.py are byte-held. A private owned Git index proves forward application and exact inverse recovery of original blob bab0291d; actual Ruff/format/strictMypy1 pass. Runtime remains UNRUN pending the official x86 slot and clean frozen source. The current P5 test at2b19ceca6d equals6b, but six P5-prefix declarations already differ on the inherited Portal branch; this patch leaves them unchanged and cannot claim final P5 source-union acceptance. Rule: validate the actual base and declaration delta before a shared guard handoff, preserve inherited divergence explicitly, and carry only the owned narrow delta into the final ordinary merge. An ambiguous abbreviated2b19 preflight was refused before the apply check; the full commit is pinned in preflight/proof.json.\n"
if b"### Phase6 released Portal tripwire transfer (2026-11-24)" in ledger_before:
    raise RuntimeError("Preserve existing ledger entry")
# All anchors and proof preconditions passed before the first documentation write.
handoff.write_bytes(new_handoff)
ledger.write_bytes(ledger_before + entry.replace(b"\n", b"\r\n") if b"\r\n" in ledger_before else ledger_before + entry)
print("Exact test-only adoption and remaining source-union limits recorded")
