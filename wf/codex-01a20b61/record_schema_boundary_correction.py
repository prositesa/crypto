"""Record the real first Linux failure and the corrected metadata test boundary."""

import hashlib
import json
from pathlib import Path


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-core-schema-01a20b61"
report = CANON / ".cache/integration/p6-schema-export-01a20b61/boundary-test-static-v1/result.json"
data = json.loads(report.read_text(encoding="utf-8"))
if not data["product_source_unchanged"] or any(row["exit"] for row in data["reports"]):
    raise RuntimeError("Corrected test contract static verification failed")
path = REPO / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8")
anchor = "## P6 bounded schema join — Codex01a20b61 / win-naji (2026-11-24)\n"
if text.count(anchor) != 1 or "P6-SCHEMA-METADATA-CONTRACT-CORRECTION" in text:
    raise RuntimeError("Preserve current schema evidence")
addition = "\n- **P6-SCHEMA-METADATA-CONTRACT-CORRECTION-20261124:** first actual joined Linux DIAG-P6-SCHEMA-EB84-B is RED2/67PASS (not3 failed tests; third finding is the failed step), exacteb84 archive49be111ab5647ce3bb9008cf1b6b80922dc046ed87ff4ef081feccb2d0ec68c7. Source review483809fb corrects the earlier P1/P2 causal assumption: ReaderThread observes schema/prefix metadata; release.schemas does not verify order effects or replay the financial journal. UPDATE order.cum_qty therefore leaves truthful six-field SchemaFacts unchanged; actual SQL/DDL damage stays unavailable. Product source remains byte-held to eb84. Only tests now assert this metadata/no-integrity-observer boundary and actual retained healthy ReaderThread cancellation followed by fresh+1ns metadata recapture, without recycling a completed result. Genuine orders.list/DbJournal audit/effect/corruption controls are retained unchanged. Ruff/format/strictMypy1 GREEN (testSHAf3cb45c6); first56-statement lint refusal retained and reduced to50 without waiver. Prior proposed native order-tamper RED->r3 proof is WITHDRAWN as wrong scope, not passing or deferred acceptance. Focused corrected Linux and full official affected qualification remain pending. Archive bytes verified, but owned cleanup is REFUSED/retained because creator lock reason differs from this session's diagnostic finisher format; no unlock/bypass. Schema proof/result must not be called GREEN until actual runtime checks.\n"
text = text.replace(anchor, anchor + addition, 1)
ledger_path = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger_path.read_bytes()
ledger = ledger_before.decode("utf-8")
title = "### A schema-metadata test assumed automatic financial-effect verification (P6,2026-11-24)"
if title in ledger:
    raise RuntimeError("Preserve the existing boundary correction")
ledger += "\n\n" + title + "\n\nThe first actual joined schema DIAG on eb84 returned67PASS/2FAIL: new tests changed order.cum_qty and expected release.schemas to raise an audit/effect-integrity failure. The real ReaderThread checks schema/prefix observation; financial operations explicitly call AuditLog.verify_new and validate materialized effects, while this metadata operation only observes SchemaFact. The independent reviewer corrected its earlier causal assumption in release-schema-boundary-review-eb84.json483809fb; product source needs no repair. Tests now distinguish unchanged metadata after an order-effect update from actual SQL-schema refusal, preserve no-write/no-observer controls, and prove a cancelled real reader Task is retained then a fresh read observes +1ns rather than reusing its result. Existing financial integrity tests are untouched. The former P1/P2 native tamper proof is withdrawn, not relabelled successful; defensive typed-exception behavior grants no financial-audit acceptance. Rule: trace the exact native operation and actual exception origin before choosing its fault injection; a neighboring operation's integrity contract does not transfer with the same ReaderThread. Ruff initially refused56statements>50; remove redundant aliases/assertions superseded by Task.result, never add a lint waiver. Current corrected test static GREEN1; runtime remains unrun at this commit.\n"
if path.read_bytes() != before or ledger_path.read_bytes() != ledger_before:
    raise RuntimeError("Concurrent result document write")
path.write_bytes(text.replace("\r\n", "\n").encode())
ledger_path.write_bytes(ledger.replace("\r\n", "\n").encode())
print(json.dumps({"status": "PREPARED_NOT_COMMITTED", "test_sha256": data["test_sha256"], "static_result_sha256": hashlib.sha256(report.read_bytes()).hexdigest()}))
