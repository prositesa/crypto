"""Cache-only exact proposal; the tracked HANDOFF is never written."""

import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/continuation-20261024/handoff-current-reconciliation"
HANDOFF = ROOT / "docs/HANDOFF.md"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


before_bytes = HANDOFF.read_bytes()
before = before_bytes.decode("utf-8")
newline = "\r\n" if "\r\n" in before else "\n"
text = before.replace("\r\n", "\n")
old_now_header = "## Now (latest checkpoint first; assistant/session ownership is on the work board)"
assert text.count(old_now_header) == 1
board_start = text.index("## Work board (claim before you start; one line per task)")
board_end = text.index("## FV rows", board_start)
board = text[board_start:board_end]
rows = {}
for line in board.splitlines():
    if line.startswith("| ") and line != "| Task | Machine | State |":
        cells = line[2:-2].split(" | ", 2)
        assert len(cells) == 3
        rows[cells[0]] = {"owner": cells[1], "state": cells[2], "line": line}

merged = "CLOSED in accepted Phase4 scope; PR9 MERGED mainbcdf167c2; see [Phase4 report](evidence/phase-4/report.md). "
updates = {
    "Phase 6 B13 provider programming (Codex retained, Grok continuation)": "ACTIVE SAME PR13, head7083411d: Grok145/corpus97/B6component70, SI6A protocol/profile149 and B5migration8 CLOSED bounded components. Server/slots v2 source+metadata frozen; native53+affected controls pending. S09/IMAGE/trusted backend/release/custody/remaining providers/fullPhase6 OPEN; accounts deferred.",
    "P5 E0 independent guardrail preparation": "Actual5causal mutants/restored8 and independent ee1ec823 CLOSED; accepted-main integration1b1de34c preserves11owned pins. ONE official full gate53913 P5-E0-FINAL RUNNING; no321/29/8 replay. Bounded E0 guardrail acceptance waits actual gate; formal LX-V/B12/fullPhase5 separate OPEN.",
    "H4 R9 economic depth equality witness041": merged + "Exact3 native baseline/causal kill/restored3 retained; source applicability qualified, no replay.",
    "Integrated180 residual gate closure": merged + "Native234/1257 pins and126 repaired original new failures retained; original180RED stays historical, no fresh execution.",
    "P4 H4 final mutation campaign": merged + "1031 original obligations resolved:1015causal+14equiv+2supersessions,1005distinct complete payloads; source binding7a64518b99. Required final97e pair and phase API already passed; no mutation replay/new credit.",
    "P5 E1 deterministic IDs foundation": "CLOSED bounded IDs foundation: actual94LinuxPASS/source74c0b891/static/independentpeer retained. Reviewed E0 source integrated into SAME PR15; IDs not replayed. Remaining E1 models/events/full gate OPEN.",
    "P5 E1 write outcomes/codes/OP4": "CLOSED bounded vocabulary: native426PASS,2NEW OP4 each10000valid,1288pins unchanged/static/ROOTpeer clean. SAME PR15 currenthead7a163 (ROOT current checkpoint); old read/92codeprefix retained. No sum/replay; models/events/fullE1 gate OPEN.",
    "P5 E1 models and ports": "ACTIVE kr4_review exact4owned new model/port paths; current repair IN PROGRESS per ROOT on SAME PR15 head7a163.18reads/7token-first write Protocols; ROOT owns exact scope metadata. Native only after coherent repair freeze; actual E3UserEvent/events member deferred, no formalE1 acceptance.",
    "P5 E1 pure-protocol scope metadata": "ACTIVE ROOT ONLY exact2metadata paths: actual5L0abstract declaration findings, independent type/body/pin controls. No NET/CRED/PROC/URL/STREAM/call grants or runtime authority. Coordinate coherent models repair checkpoint/native; do not reopen E0 stage-bound empty-table proof.",
    "P4 whole-gate KR12 replay/schema repair": merged + "Focused native53 on6d8 retained; V2 typed optional settlement operands and exact legacy None bytes covered. Final97e pair/property/API no longer pending.",
    "P4 actual property-count completion": merged + "Actual40unique properties each10000passing/0failing:37new97e+3qualifiedR14, seal2cafb852. Worker94629 terminal, no replay.",
    "P4 whole-gate guard package/import metadata": merged + "Focused4native controls retained; pure SettlementPool type/inert package/MANIFEST exact allowlist. Final phase verification passed.",
    "P4 whole-gate R8 pre-flow ledger ownership": merged + "Focused18native controls retained; pure pre-flow delegator/61oldASTs exact; no working-limit change. Final phase verification passed.",
    "P4 whole-gate catalog retry fixture diagnosis": merged + "Focused7native97e controls retained; isolated10s contract fixture and unchanged PAPER/SIM positive commands. Product deadlines/budgets unchanged.",
    "P4 R12 whole-run weight meter": merged + "Native16/ca99b3257 retained. Actual final public CHECK weight56 over147.2s, below40 expectation unmet; no new mandatory threshold. Meter/consumer and final source qualified; no pending Phase4 gates.",
    "P4 final phase report": "CLOSED/PUBLISHED/MERGED with PR9 mainbcdf167c2: [report](evidence/phase-4/report.md), literal phase-exit passedTRUE/6e889b86, final peer clean. No report/Phase4 acceptance work remains; source evidence stays immutable.",
    "P4 R12 public boundary repair": merged + "Repair13native+clock2+meter16 retained. Actual final unwrapped public CHECK EXIT1 REJECTED/ASCII147.2s/lifetime56;3missing production facts+4optional read TIMEOUTs remain explicit in report. This is no approval/LIVE readiness claim; old EXIT4 preserved historical.",
    "R14 three finite property domains": merged + "Exact3properties actual10000passing each,1255pins/static/independent reviews retained and qualified into final40. PR11 component incorporated; no replay.",
    "P4 H3 paused gate hardening recovery": merged + "177nativePASS/1256pins, D17 correction,7causal kills/restores/two independent reviews retained. PR12 component incorporated; no H4/final Phase4 acceptance debt.",
    "KR6 public-read foundation, offline preparation": "ACTIVE SAME PR10 final combined gate18911 RUNNING after accepted-main integration. Foundation117uniqueWindows/Linux/static5/causal K6-5/independent reviews/5byte-exact fixture blobs retained; no117 replay. FullKR6 wiring/runtime/dependencies remain separate OPEN; no Phase4 reopening.",
    "Coherent phase4/venue integration review": merged + "Source97e pairGREEN/40properties/final reviews/literal phase API passed. No Phase4 acceptance work remains.",
    "Shared gate closure and coherent integration review": merged + "Six original causal clusters and native lazy import/UTF8/host scope/Kraken fixtures incorporated once. Earlier combined/isolated RED evidence retained historical, not a current claim or requested gate.",
    "P4 H1/H2 stopped hardening recovery": merged + "755distinctWindows causal union/1007nativeLinux retained; H2exact native whole-order cost and H1guards incorporated. Integrated ARM applicability/final phase acceptance closed; no old755 replay.",
    "KR1 settlement/risk rows, scanner close-out": merged + "Financial336f/native scanner/test repairs and independent20/20 retained; original task RED logs immutable. Later Kraken runtime integration beyond accepted scope follows its own plan, not a repeated old gate.",
    "MV8 OKX public REST/codec, final review repair": merged + "Sourcec414/configreuse335df and139distinctOKXunion retained; original RED logs immutable. Later MVwiring/runtime remain own task obligations, no old gate replay.",
    "KR5 Kraken book sync": "INCLUDED in accepted PR9 Phase4 source scope; sourcebf377c03f/174uniqueWindows+Linux/3mutants/source review retained. Old PR5/fullgate/ARM wording is historical integration debt resolved by accepted Phase4 qualification where applicable. Missing46960 rawcapture replay remains separate explicit Kraken extension debt; no claim of later fullKR5/runtime completion.",
    "Phase6 B6/SI6A protocol/profile preparation": "CLOSED bounded pure component: actual149LinuxPASS/1356pins/static/independentfbc0 retained (not estimate156). B5migration8 also CLOSED separately. Real server native53 is next on7083411d; IMAGE/custody/attestation/release/fullPhase6 OPEN.",
    "Phase6 SI6A server and slots": "ACTIVE SAME PR13 head7083411d10ebddb87d3f0c1284237104bc56bdb0.4source paths+bounded-close v2 frozen/staticPASS; exact scanner only NET imports socket/calls start_unix_server. ROOT owns MANIFEST/exact socket controls.53native+affected controls pending coherent checkpoint; synthetic backend proof grants no IMAGE/custody/attestation/ledger authority.",
    "Phase 4 R5, R6, R7, then the chunk A reviews (A-limits, A-math, A-mutation)": merged + "Historical R5/R6/R7/chunkA green and reviews retained in archived row; its old 'Open forR9/ARMnotdone' text is no current Phase4 acceptance work. Final report owns qualified financial/math/ARM scope, no fresh evidence inferred.",
    "P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9)": merged + "Final native pair/40statistics/reviews/literal API passed. Reuse evidence; H5/later runtime integration stays with its owners.",
    "MV and KR continuation (MV2...MV16, KR1...KR25)": "ACTIVE extension coordination under existing ROOT ownership. Accepted Phase4/MV0-MV1-MV14/KR0-KR1-KR12 prerequisite scope is incorporated in mergedPR9; do not restart oldPR4 finalgate/recovery. SAMEPR10 foundation finalgate18911 continues; other MV/KR task slots/runtime remain individually OPEN until proved, no blanket multivenue completion.",
}
assert set(updates) <= set(rows)
changes = []
for task, state in updates.items():
    old = rows[task]
    new_line = f"| {task} | {old['owner']} | {state} |"
    assert board.count(old["line"]) == 1
    board = board.replace(old["line"], new_line, 1)
    changes.append({"task": task, "owner_unchanged": old["owner"], "before": old["line"], "after": new_line})

current_now = """## Now (single current state; 2026-10-24; owners remain on the work board)

- **Phase4 CLOSED / published / merged.** PR9 merged at19:14:34UTC into
  `bcdf167c247d69bc2fe3efba9015a9eb42b021dc`; canonical received it.
  [Published report](evidence/phase-4/report.md) and [merged PR9](https://github.com/prositesa/crypto/pull/9)
  are current. Same97e final gate pair GREEN,40properties each10000passing, qualifiedH4/ARM,
  final independent reviews and literal phase-exit passedTRUE/6e889b86 are complete.
  No Phase4 acceptance work remains. Do not replay pair/property/H4/KR12/ARM/old residual checks.
  Actual public CHECK EXIT1 REJECTED/147.2s/weight56,3missing facts+4TIMEOUTs remain honest
  limitations in the report; this is no production readiness or LIVE authority.
- **Only existing official full gates continue:** PR10 KR6 gate18911 and PR14 E0 gate53913.
  PR14 frozenhead1b1de34c retains reviewed11source pins;5actual mutants/restored8 are CLOSED.
  Both original E0 pytest containers were last observed alive near99percent CPU. No terminal
  result is claimed. Keep one run each; no117/321/29/8 or previous component replay.
- **PR13 / Phase6 active:** currenthead`7083411d10ebddb87d3f0c1284237104bc56bdb0`.
  Grok145/corpus97/B6component70/SI6Aprotocol149/B5migration8 bounded deliveries are CLOSED.
  Server/slots4+bounded-close v2 are frozen/staticPASS; native53+affected exact controls are
  pending ROOT coherent metadata/checkpoint. ROOT owns MANIFEST/socket scope; author4stayfrozen.
  S09, real tool watcher/backend/IMAGE/custody/attestation/release/ledger and fullPhase6 remain OPEN.
- **PR15 / Phase5 active:** ROOT currenthead`7a163`; IDs94 and write vocabulary426 with
 2NEW OP4x10000 are CLOSED bounded components. kr4_review owns the4model/port repair paths;
  ROOT owns exact5abstract-declaration scope metadata. Models repair/native/fullE1/events remain
  OPEN. No runtime/network/signing/call authority follows from Protocol grants or vocabulary.
- **Other ownership preserved.** Kimi's existing FV verification, router/recorder and unknown
  SI/provider claims below are not taken over or silently completed. Accounts/subscriptions are
  user-deferred; no sign-in/paid call/capture/deploy is required or authorized by this checkpoint.
  FullPhase5/6 and later H5/runtime integrations remain distinct from accepted Phase4.
- **NEXT:** consume existing PR10/14 terminal evidence once available; ROOT completes coherent
  PR13 server metadata/native checkpoint and PR15 repaired models/scope. Update this one Now
  and the corresponding board row in the same commit after every actual result; older entries
  below are history, never a request to resume completed work.

"""

old_board = text[board_start:board_end]
text = text[:board_start] + text[board_end:]
history_header = "## Historical checkpoints (superseded; not current claims or instructions)\n\nThe complete earlier checkpoint bytes are retained below for provenance. Only the single Now\nsection and current work board above describe active work; later authoritative evidence wins.\n"
assert text.count(old_now_header) == 1
text = text.replace(old_now_header, current_now.rstrip() + "\n\n" + board.rstrip() + "\n\n" + history_header, 1)
text = text.replace('## Earlier "Now" entries (2026-10-19 onwards; Codex laptop sequential continuation)', '## Earlier historical entries (2026-10-19 onwards; Codex laptop sequential continuation)', 1)
old_summary_note = "ملخصات المتابعة الأقدم أدناه تاريخية؛ حالة العمليات الحالية في أول Now ولوحة العمل."
assert text.count(old_summary_note) == 1
text = text.replace(old_summary_note, old_summary_note + "\n\n### ملخصات تاريخية — ليست الحالة الحالية", 1)

after_bytes = text.replace("\n", newline).encode("utf-8")
assert HANDOFF.read_bytes() == before_bytes
OUT.mkdir(parents=True, exist_ok=True)
for name, payload in [("before-HANDOFF.md", before_bytes), ("after-HANDOFF-proposed.md", after_bytes), ("current-Now-proposed.md", current_now.replace("\n", newline).encode("utf-8")), ("before-board.md", old_board.replace("\n", newline).encode("utf-8")), ("after-board-proposed.md", board.replace("\n", newline).encode("utf-8"))]:
    destination = OUT / name
    assert not destination.exists()
    destination.write_bytes(payload)
patch = "".join(difflib.unified_diff(before.splitlines(keepends=True), after_bytes.decode("utf-8").splitlines(keepends=True), fromfile="docs/HANDOFF.md (original4d297)", tofile="docs/HANDOFF.md (cache-only proposal)"))
(OUT / "proposal.patch").write_text(patch, encoding="utf-8", newline="")
unchanged = [task for task in rows if task not in updates]
assert all(rows[task]["line"] in board for task in unchanged)
assert all(item["owner_unchanged"] in item["after"] for item in changes)
assert text.count("## Now (") == 1
report = ROOT / "docs/evidence/phase-4/report.md"
receipt = {
    "status": "CACHE_ONLY_PROPOSAL_READY_ROOT_REVIEW_REQUIRED",
    "canonical_head_observed": "4d297e9967babc93fe69e2c797522fa8420b7ed3",
    "before_sha256": digest(before_bytes),
    "after_proposed_sha256": digest(after_bytes),
    "tracked_handoff_unchanged": HANDOFF.read_bytes() == before_bytes,
    "report": {"path": str(report), "sha256": digest(report.read_bytes())},
    "board_total_rows": len(rows),
    "board_state_updates": len(changes),
    "owner_fields_changed": 0,
    "board_rows_deleted": 0,
    "board_rows_unchanged": unchanged,
    "changes": changes,
    "structure": {"single_current_Now": True, "board_moved_below_current_Now": True, "all_old_checkpoint_body_bytes_retained": True, "old_Now_heading_and_EarlierNow_heading_marked_historical": True, "old_Arabic_summaries_explicitly_historical": True},
    "authority": {"Phase4": "canonical report + actual formal-exit/merged Now entry; no re-execution", "PR13_head": "origin/kimi/p6-chatgpt-provider read-only observed7083411d fullhash", "PR15_head_status": "ROOT current task authority7a163; guessed origin/codex/p5-e1-orders ref absent, no fetch/Git mutation or claim of verified branch ref", "PR10_PR14_gates": "ROOT current18911 and owned existing53913; no new snapshot/run"},
    "limits": ["Proposal may be stale if ROOT updates HANDOFF after captured beforeSHA; exact-match/re-read before adoption.", "KR5 raw46960 capture and unrelated MV/KR task/runtime obligations remain separate; never infer blanket completion.", "Unknown/other-assistant owner rows retained verbatim, including Kimi/FV/router/SI7/account historical claims.", "No production/test/docs/Git/index/network/check mutations or execution performed."],
    "artifacts": {},
}
for path in OUT.iterdir():
    if path.is_file() and path.name != "receipt.json":
        receipt["artifacts"][path.name] = {"path": str(path), "sha256": digest(path.read_bytes())}
(OUT / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT / "receipt.json"), "sha256": digest((OUT / "receipt.json").read_bytes()), "status": receipt["status"], "rows": len(rows), "updated": len(changes), "unchanged": len(unchanged), "source_unchanged": receipt["tracked_handoff_unchanged"]}))
