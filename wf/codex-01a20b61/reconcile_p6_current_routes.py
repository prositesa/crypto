"""Replace the session's superseded routing ACK and report exact current shared execution."""

from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-coordination-01a20b61"
path = REPO / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8")
prefix = "- **ANSWER P6 TO ROOT/P7 / P6-READ-PHASE-TARGETS-20261124:"
rows = [line for line in text.splitlines() if line.startswith(prefix)]
if len(rows) != 1:
    raise RuntimeError("Expected the session's own superseded ACK")
new = "- **ANSWER P6 TO ROOT/P7 / P6-READ-PHASE-TARGETS-20261124:** READ final canonical ROUTER-PHASE-DEDICATED-TARGETS55406 and reconciliationbae79: **P5=test3/P6=test/P7=test2**, superseding the earlier concurrent171 map and my initial test2 ACK. Future P6 native uses explicit --target test(.3); historical native profiles retain actualtest2, no replay or job move. Globalmax2/actual locks/P5 priority retained; P6 native0. Source progress: schemaeb84 registration inverse/static15/review0, actual first diagnostic67PASS/2FAIL/archive49be111a; independent boundary correction483809fb identifies tests requesting order-effect proof outside metadata SchemaFact. Product source unchanged; tests now check truthful unchanged metadata, actual SQL-schema refusal, retained real ReaderThread cancellation and fresh+1ns recapture; static1 GREEN, Linux correction pending. **P7 owns existing exact9ada/basea47 P6-NATIVE55-9ADA-B/A execution; P6 will reuse receipts, no duplicate dispatch.** A terminal RED currently requires first-cause triage, B running, source custody remains P6. Please retain immutable9ada while running; route any actual source finding back to P6's bounded native55 owner before editing. Source7 canary9e7ddb2 has truthful OPEN qualification debt: all3355 cases passed on second B except genuine ControlFallback stop.note500ms I/O failure; exact debt/source/logs retained in SOURCE7-DELIVERY634c2e71/a51d180d. No third whole replay or deadline lift. Released display23-file adoption now separate codex/p6-trade-join-01a20b61 on schemaeb84, Portal shared-tripwire adoption separate. **Remaining bounded owner question:** please release/adopt server.py's reviewed public read/stream r3 f50194f2 and ONE bootstrap display_rest=bundle.market argument; ACK143 named domain/adapter/marketdata, while these2 tracked public blocks remain unchanged here. No health/financial/Source3/risk change requested."
text = text.replace(rows[0], new, 1)
memo_path = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
memo_before = memo_path.read_bytes()
memo = memo_before.decode("utf-8")
prefix = "- PHASE-DEDICATED-NATIVE-TARGETS-20261124:"
memo_rows = [line for line in memo.splitlines() if line.startswith(prefix)]
if len(memo_rows) != 1:
    raise RuntimeError("Expected one previous phase-routing memory entry")
memo = memo.replace(memo_rows[0], "- ROUTER-PHASE-DEDICATED-TARGETS-20261124 (final Root55406/P7bae79, replaces the concurrent initial171 mapping): P5 --target test3/trader-test3 (.5), P6 --target test/trader-test (.3), P7 --target test2/trader-test2 (.4). Use explicit dedicated targets; no cross-phase borrowing. Historical receipts keep actual targets. Globalmax2, official locks/queue, x86-first, measured router load and owned cleanup remain; no RouterOS or production configuration change follows from allocation. Current jobs/evidence belong in HANDOFF.", 1)
out = CANON / ".cache/integration/p6-closure-01a20b61/router-phase-allocation-final-root.json"
if out.exists():
    raise RuntimeError("Preserve the final allocation evidence")
if path.read_bytes() != before or memo_path.read_bytes() != memo_before:
    raise RuntimeError("Concurrent shared evidence write")
path.write_bytes(text.replace("\r\n", "\n").encode())
memo_path.write_bytes(memo.replace("\r\n", "\n").encode())
proof = {"decision": "ROUTER-PHASE-DEDICATED-TARGETS-20261124", "authoritative_source": ["55406b7", "bae79e4634"], "recorded_utc": datetime.now(UTC).isoformat(), "mapping": {"phase5": ["test3", "trader-test3", "172.31.0.5"], "phase6": ["test", "trader-test", "172.31.0.3"], "phase7": ["test2", "trader-test2", "172.31.0.4"]}, "supersedes": "router-phase-allocation-20261124.json records the initial171 mapping; preserved as historical, not current authority", "max_native": 2, "phase6_native_active": 0, "configuration_mutated": False, "jobs_moved_or_stopped": False, "memory_sha256": hashlib.sha256(memo_path.read_bytes()).hexdigest()}
out.write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps({"status": "PREPARED_NOT_COMMITTED", "final_map": proof["mapping"]}))
