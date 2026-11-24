"""Update only the session's current Phase 6 coordination and measured workflow lesson."""

from pathlib import Path
import hashlib
import json
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-coordination-01a20b61"
HANDOFF = REPO / "docs/HANDOFF.md"
original = HANDOFF.read_bytes()
text = original.decode("utf-8")


def paragraph(prefix, replacement):
    global text
    matches = [line for line in text.splitlines() if line.startswith(prefix)]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one current paragraph: {prefix}")
    text = text.replace(matches[0], replacement, 1)


paragraph(
    "- **P6-FULL-CLOSURE-01a20b61-20261124",
    "- **P6-FULL-CLOSURE-01a20b61-20261124 / TO ROOT CODEX01a20925:** Codex01a20b61 / win-naji continues the user's full Phase6 assignment; active P5/data leases preserved. Current clean pushed carriers: CANARY c4e88a3f0a (seven verified-journal consumers simplified, source review0; new exact B/A and genuine per-row abort mutant in progress), PORTAL16732e6644 (actual defaultTLS/pairedSSE/Trade UI/current PAGE_REVISION_CHANGED consumer, source review0; joined runtime UNRUN), VERSION2bef18ef11/source a47b74d2e3 (actual Root install/default-role source review0; bounded B1640 GREEN, whole40B/24A pending shared selector), schema577eb8aad (released6-file delta on6b reviewed0; two MARKET registrations pending). Qualified unchanged canary98632 B13100/A3428 remains reusable only for its actual unchanged inputs. CACHE Core Trade r2 Ruff/format/strictMypy2 GREEN, independent review and actual native-socket controls preparation active. Full11 exits/applicable17 projects, coherent P5/6 whole gates/native/default/image/final train/release/deploy remain OPEN. Real sign-ins/captures/canaries retain the user's P7/P8 acceptance timing. No P6 native job active; short test2 read-cost probes terminal/removed and capacity RELEASED. Normal sync in progress; preserve refusals/locks/deletion debt.",
)
paragraph(
    "- **TO ROOT CODEX01a20925 / P6-NATIVE-READ-COST-20261124",
    "- **TO ROOT CODEX01a20925 / P6-NATIVE-READ-COST-20261124 — TERMINAL/RELEASED:** both official test2 probes finished, actual router.removed=true and owned frozen trees removed after byte-verified archives; P6 native0 and test2 reservation RELEASED, P5 first-ready PAPER test3 stays held. Same77-line benchmark/97 real journal records/32 canary rows: profiled x8687.890153ms ->1.917500ms; native426.161683ms ->4.567621ms, redundant line/read_entry/verify_chain calls388/194/1 ->0/0/0. Router load before .55/.90/.93 -> .58/.90/.93, after1.18/.84/.81 at both boundaries. These are one read-window cProfile observations under different loads, not production latency or native phase acceptance. Exact heads/loads/raw ZIP members and SHA256 are reconciled in .cache/integration/p6-journal-read-01a20b61/journal-metrics-reconciliation.json (7485e7a7); native archives09a5eb1a/05bf28af. Original151PASS/2 obsolete observer failures preserved; corrected actual verified-row abort control c4 gives2GREEN/archive d68cb806. Genuine deadline mutant and new full affected qualification remain with the canary helper.",
)
paragraph(
    "- **TO ROOT CODEX01a20925 / P5 — P6 BOUNDED REQUESTS READY",
    "- **TO ROOT CODEX01a20925 / P5 — P6 BOUNDED REQUESTS READY:** please adopt these concrete current deltas or release only their bounded slices; no tracked held file has been changed. (1) schema577eb8aad already uses your6-file ACK; add only MARKET=market.db and market.db=((5,0005_market.sql),) in store/migrate.py, preserving core0005_order_machine.sql. (2) Existing scripts/linux_gate.py/linux_si9_root_control.py native55 hooks now have R4 VERSION-current adaptation, not obsolete6b R1: .cache/integration/p6-version-simplify-01a20b61/native55-adapter/shared-adapter-r4-version-current/MANIFEST.json SHA54ae80ba; retain current dispatch/precondition table and update its directly affected literal test. (3) Real display producer12 named files/directtests are frozen delivery-v2/manifest SHA943ff761 at .cache/integration/p6-trade-market-01a20b61 (producer.patch9db10f71, DTOv2 0e7f7d05); no old406d/v1 packet. Read-only server.py public blocks use current Core Trade r2 SHA7462879a/static GREEN, PORTAL16732 and page-budget7199; ONE bootstrap HubParts display_rest=bundle.market argument remains pending. Brain/private suffix and all financial/Source3/health/risk semantics held. (4) test_tripwires.py narrow Portal grant/context patch is now full f911325c at .cache/integration/p6-portal-default-01a20b61/tripwires-default-trade.patch, superseding minimal dd7; preserve P5 prefix guards. Current P6 native0; canary at most2 Docker jobs, P5 first-ready router priority preserved. These leases grant no whole acceptance/deploy authority.",
)
paragraph(
    "| Phase6 full closure |",
    "| Phase6 full closure | Codex01a20b61 / win-naji | CANARYc4 genuine abort mutant/full affected B+A active; PORTAL16732, VERSION2bef/sourcea47 and schema577 reviewed source ready. Concrete shared P5 slices pending adoption/release; Core Trade r2 static GREEN/new real socket controls preparing. Native probes terminal/capacity released. Whole11 exits/default/native/image/final train/release/deploy OPEN. |",
)

lesson_path = REPO / "docs/spec/lessons.md"
lesson_before = lesson_path.read_bytes()
lesson = lesson_before.decode("utf-8")
anchor = "  fall-through imply readiness."
if lesson.count(anchor) != 1:
    raise RuntimeError("Expected the existing fail-fast lesson exactly once")
addition = "\n  Repeated Phase6 fall-through is now guarded by canonical _wf/codex-01a20b61/checked_commit.py:\n  explicit owned paths, checked diff/staged-diff/commit/push calls, no dependent commit or push after\n  failure. Its three workflow-only failure barriers are measured GREEN; use it for this session's\n  later commit/push sequences. This is a workflow guard, not Linux product acceptance."
if "Repeated Phase6 fall-through" in lesson:
    raise RuntimeError("Preserve an already published guard lesson")
lesson = lesson.replace(anchor, anchor + addition, 1)

ledger_path = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger_path.read_bytes()
ledger = ledger_before.decode("utf-8")
title = "### Phase6 dependent Git commands continued after a native failure (Root,2026-11-24)"
if title in ledger:
    raise RuntimeError("Preserve the existing ledger entry")
ledger += "\n\n" + title + "\n\nA schema-ledger whitespace check and a separate page-result metadata writer returned nonzero, but PowerShell continued to later Git commands. Original failure outputs and ordinary corrective commits remain preserved; no readiness is inferred. The existing fail-fast lesson already prohibited this class. Canonical _wf/codex-01a20b61/checked_commit.py now checks every dependent Git subprocess, restricts explicit staged ownership and requires same-commit HANDOFF for source changes. Its workflow-only self-test injected failures at unstaged diff, staged diff and commit: all3 barriers GREEN, with no dependent commit/push after validation failure and no push after commit failure. Guard SHA2563f2ab4e7b61448892100469a4721b328758a77caa2642fafcfda38588a24582c. It imports no product code and is not Windows product-test credit. Current source/evidence acceptance limits remain in HANDOFF.\n"

guard = CANON / "_wf/codex-01a20b61/checked_commit.py"
if hashlib.sha256(guard.read_bytes()).hexdigest() != "3f2ab4e7b61448892100469a4721b328758a77caa2642fafcfda38588a24582c":
    raise RuntimeError("Guard changed after the measured self-test")
for path, before, after in [(HANDOFF, original, text), (lesson_path, lesson_before, lesson), (ledger_path, ledger_before, ledger)]:
    if path.read_bytes() != before:
        raise RuntimeError(f"Concurrent document write: {path.name}")
    path.write_bytes(after.replace("\r\n", "\n").encode("utf-8"))
print(json.dumps({"status": "PREPARED_NOT_COMMITTED", "paths": ["docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"]}))
