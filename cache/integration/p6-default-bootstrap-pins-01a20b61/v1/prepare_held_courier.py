"""Reuse original courier and publish current metadata without importing it."""

import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-bootstrap-pins-01a20b61"
HEAD = "c5933442f8b356c61652927e8dc1d6df5204de99"
OLD = C / ".cache/integration/p6-default-native-control-01a20b61/v3-native-courier"
A = OLD.parent / "v4-current-c593-held"
assert not A.exists()
A.mkdir()
assert subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip() == HEAD
assert not subprocess.check_output(["git", "-C", str(W), "status", "--porcelain"])
raw = (OLD / "native_courier.py").read_bytes()
text = raw.decode()
text, count = re.subn(r'^HEAD = "[0-9a-f]{40}"$', f'HEAD = "{HEAD}"', text, flags=re.M)
assert count == 1
text = text.replace('SOURCE = CANON / ".claude/worktrees/p6-phase-join-01a20b61"', 'SOURCE = CANON / ".claude/worktrees/p6-default-bootstrap-pins-01a20b61"')
text = text.replace('AREA = CANON / ".cache/integration/p6-default-native-control-01a20b61/v3-native-courier"', 'AREA = CANON / ".cache/integration/p6-default-native-control-01a20b61/v4-current-c593-held"')
text = text.replace('PAYLOAD_MAP = AREA.parent / "v2-resource-causal/PAYLOAD-REFERENCE-INPUTS.json"', 'PAYLOAD_MAP = AREA / "PAYLOAD-REFERENCE-CURRENT.json"')
text = text.replace("actual4c23 contextual review", "actual current whole-source contextual review")
text = text.replace("actual84 contextual review", "actual current whole-source contextual review")
(A / "native_courier.py").write_text(text, encoding="utf-8", newline="\n")
old_tree = ast.parse(raw)
new_tree = ast.parse(text)
for name in ("run", "fixed_arguments", "_one_summary", "_json", "_write"):
    before = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    after = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert ast.dump(before, include_attributes=False) == ast.dump(after, include_attributes=False)
(A / "native_timing_projection.py").write_bytes((OLD / "native_timing_projection.py").read_bytes())
reference = json.loads((OLD.parent / "v2-resource-causal/PAYLOAD-REFERENCE-INPUTS.json").read_bytes())
reference["source_head"] = HEAD
reference["status"] = "CURRENT_REFERENCE_MAP_ONLY_HELD_NOT_EXECUTED"
reference["current170_three"] = {
    "trader_safebox_bootstrap-0-py3-none-any.whl": {"path": str(C / ".cache/integration/p6-sbox-build-5f05-01a20b61/trader_safebox_bootstrap-0-py3-none-any.whl"), "sha256": "67f54f2ae9f1de191e3022801ac14638cc160de23a8b4c97fbf702edc3281647"},
    "source.json": {"path": str(C / ".cache/integration/p6-sbox-build-5f05-01a20b61/source.json"), "sha256": "04581cec17006a2312624c2390ec5c0de6e958c9f9c5e28e5455f4da3bc02dbb"},
    "safebox.lock": {"path": str(C / ".cache/integration/p6-sbox-build-5f05-01a20b61/safebox.lock"), "sha256": "3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d"},
}
reference["build_binding"] = "Source1 c593 moves the original helper's same fixed3 references; no courier override or runtime read occurred."
(A / "PAYLOAD-REFERENCE-CURRENT.json").write_text(json.dumps(reference, indent=2) + "\n", encoding="utf-8")
paths = ["scripts/linux_gate.py", "scripts/linux_si9_root_control.py", "scripts/linux_trade_portal_control.py", "scripts/linux_trade_portal_data.py", "scripts/linux_default_ca_control.py", "tests/unit/service/default_ca_native_controls.py"]
source_pins = {p: hashlib.sha256((W / p).read_bytes()).hexdigest() for p in paths}
observations = {
    "status": "CURRENT_ORIGINAL_PRODUCER_CONTRACT_READ_ONLY_NO_IMPORT",
    "source_head": HEAD,
    "source_pins": source_pins,
    "source1_delta": "Only scripts/linux_default_ca_control.py3 literals; helper is outside build174/MF343",
    "build174_applicability": {"path": str(C / ".cache/integration/p6-sbox-build-5f05-01a20b61/applicability-f810/APPLICABILITY.json"), "sha256": "b4f1c399c0c19cd56c8db192497d947557ba6deda541aad87e9aeaedcdbf208f", "source1_outside174_proof": "git diff f810..c593 names only helper+docs3; actual package/build/manifest objects held"},
    "original_native_argv": ["router-pytest", "--leg", "B", "--target", "test", "--label", "FRESH_LABEL", "--root-control", "core-trade-portal"],
    "receipt_call": "q.receipt.run_receipted(..., diagnostic=True, expected=frozen_before)",
    "why_diagnostic_receipt": "Original command_leg rejects --root-control as qualifying pytest; ordinary tool-selected B/requiredA must already have independent qualifying receipts.",
    "original_terminal_producer": "linux_gate.router_role_main and linux_trade_portal_control.findings",
    "actual_terminal_fields": ["qualification=NATIVE_TRADE_PORTAL_CONTROL_ONLY", "namespace_removed", "pack.role_inputs", "source-guard.held/head/inputs", "original root_control_source5", "complete", "machine=aarch64"],
    "original_native_result_has_no_wholephase_acceptance": True,
    "outer_seconds": 180,
    "qualification_producer": str(C / "_wf/claude-85437152/qualify.py"),
    "full_B_required_A_binding": "UNBOUND. Need actual qualifying result.json/source.json/preGate output/receipts/byte archives on this actual source and normal-main scope. Derive all selectors via receipt.selected_scope. Reject diagnostic, RED, component-only2-path99 and missing A. No labels or counts substitute for selectors.",
    "review_producer": "SAME p6_integrated_review actual40context+new3literal pending; cbb24e was scoped34, not whole-source authority. No status normalization or new review-grant schema.",
    "current_holds": ["Whole-source closure and protected HYG/keys11 are not adopted", "Actual whole B/requiredA receipts are unavailable", "SAME review new3literal pending at preparation", "No current executed native/default/PAPER acceptance", "Production Source17 budgets remain None/HOLD; component observations do not choose budgets"],
    "original_courier_run_AST_held": True,
    "driver_CLI_has_no_execute": True,
    "product_import_tests_PLAN_execution_SSH_native": 0,
}
(A / "ORIGINAL-CONTRACTS.json").write_text(json.dumps(observations, indent=2) + "\n", encoding="utf-8")
(A / "ROOT-BINDING.md").write_text("""This immutable preparation reuses the original V3 courier lifetime. Its CLI has no execute route; no PLAN was executed. Current source is c5933442f8b356c61652927e8dc1d6df5204de99 in the isolated returned helper branch. Later integration or source changes require an actual contextual version, never stale-head reuse.

The original fixed command is:

    router-pytest --leg B --target test --label FRESH_LABEL --root-control core-trade-portal

After actual source/review/full normal-main qualifying B and tool-required A are independently ready, Root may bind the original callable:

    native_courier.run(q, fresh_label, verify_ready=actual_current_source_and_B_A_reader, verify_terminal=original_result_adapter, observe_load=existing_RouterLink_centralClock_observer, project_timing=native_timing_projection.project_timing)

`q` is the existing shared qualify module. `verify_ready` runs BEFORE any load observation, evidence directory, freeze or remote operation. The current preparation has no bound readiness reader and must remain HOLD: cbb's scoped34 review and P2-only99 cannot satisfy whole-source or B/A requirements. Read the SAME actual reviewer artifact using its real producer schema after publication, without normalizing a partial status into closure. Read actual qualify result/source/preGate artifacts; derive exact full B and required A through the original selected_scope. Require original unchanged clean detached receipts, verified archives and owned cleanup. Never accept manually narrowed or diagnostic legs as these prerequisites. If A is not selected, no invented A run is needed.

The unchanged courier delegates the only native job to original run_receipted(diagnostic=True). This fixed component route intentionally cannot qualify as ordinary pytest. Original Gate findings, report schema, source guard and namespace retirement remain the sole native judge. `native_bindings.py` supplies the mechanical current-codec adapter and the already-used fixed RouterLink/centralClock public load observer; it supplies NO source-readiness grant. The adapter calls the ORIGINAL trade-portal findings function rather than copying its grammar. Unknown/RED/partial/failed cleanup retains the freeze and original error. Required fields are namespace_removed, pack.role_inputs and source-guard.held/head/inputs, not ordinary pytest router.removed/job/label fields.

Original fixed180/defaultRoot, profile/UIDs/source producer/IMAGE hashes remain under the existing native case. No new Root implementation/controller/case is introduced. The source1 correction moves the original helper's wheel/source hashes and fixed build path together; all original full census/lock/hash refusals remain. Existing build5f05/wheel67f54 and original27+current3 artifacts are reused. The parent174 applicability proof is referenced, not repeated; no wheel/ZIP/package source was opened. The original fresh_artifacts will perform the one actual frozen native-job payload read.

Production budgets None/HOLD, default boot, PAPER/recovery, whole phase and release/deploy remain open. Timing helper keeps original raw pointers, signed NS observations and UNMEASURED gaps; it chooses no production budget. The native case itself explicitly reports default_boot_accepted=False/paper_accepted=False/phase_accepted=False. Router load is a before/after public read, not peak or causal performance proof.
""", encoding="utf-8")
print(json.dumps({"area": str(A), "source_head": HEAD, "courier_lifecycle_AST_reused": True, "status": "CACHE_PREPARATION_ONLY_HOLD"}))
