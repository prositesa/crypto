"""Freeze concrete TEST-FIRST and later product packets without source writes."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Packet cwd differs")
path = "tests/unit/service/test_native_paper_protection.py"
base = (HERE / "base_test_native_paper_protection.py").read_bytes()
candidate = (HERE / "test_native_paper_protection.py").read_bytes()
before, after = ast.parse(base), ast.parse(candidate)
def defs(tree):
    return {n.name: ast.dump(n, include_attributes=False) for n in tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
old, new = defs(before), defs(after)
held = {name: value == new[name] for name, value in old.items()}
if not all(held.values()):
    raise RuntimeError("An original protection control changed")
text = candidate.decode()
if 'for child, borrower in tuple(owner.pending.items()):' not in text or 'if borrower is caller and not child.done():' not in text:
    raise RuntimeError("Failure cleanup is not exact-borrower owned")
if text.count('child.cancel()') != 1:
    raise RuntimeError("Unexpected cancellation path")
patch = "".join(difflib.unified_diff(base.decode().splitlines(keepends=True), text.splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
(HERE / "regression.patch").write_text(patch, encoding="utf-8", newline="\n")
contracts = {
    "source_pin": "6cb462357fd8ccfd64699b21a01981f53e34b404",
    "settings_before_async": "Existing system_cases._functional_system_source_error_inputs strictly captures actual Core config, seeds versioned/audited EXEC_GATE_READ_TIMEOUT_MS and WRITE=FUNCTIONAL30s, returns actual settings/store tuple; no DTO/model bypass",
    "runtime_reads_writes": "actual_core already seeds exec.journal.db_timeout_ms and exec.report.wait_ms=FUNCTIONAL30s; Runtime constructor reads these into _read_wait/_report_wait; actual ExecutionStoreRuntime journal and Paper DB busy_timeout use FUNCTIONAL30s",
    "transport": "Only this actual LoopbackRig instance's settings method forwards to original BinanceReadSettings constructor with connect/write/read/total=FUNCTIONAL30s; typed constructor accepts positive fields with total>=max(connect,read); original clock policy/endpoints/peer values unchanged, no class-wide patch",
    "funding": "actual_initial_case uses original real HTTP/WS peer and NativePaperFunding.refresh(deadline=Clock+FUNCTIONAL_NS,max_age=3s), settled rows -0.0002500/0.0003000 and synthetic forecast0.00010000; fresh_public_peer_then_quiet requires newer genuine mark reception then drains peer. No TTL lift/stamp/new calculation",
    "active_boundary": "_active_case calls actual initial source/start, real fresh funding, restore_initial_risk and ACTIVE configuration FULL before returning existing case; no forged active/human/root/receipt",
    "subject": "No fill/normal cover is claimed. Test targets real negative-before-origin protection child invoking actual Runtime retained callback and same physical Store Writer; one original injected error, no financial write",
    "borrower": "protect_primary records owner.pending[retained]=exact test caller. Failure cleanup releases gate then cancels only entries whose borrower is caller; all unexpected sibling Tasks remain real debt",
    "pass": "Actual callback error reaches child before finally gate releases; physical_reaped true, original full _retired false and actual Store Writer open. External close entered but pending. Release gate, original retire_stage barrier/loans and pending complete; original caller error identity and actual close original/group debt preserved; no cancellation",
    "old_red": "On old product error_observed wait raises original functional TimeoutError; failure-only scalar record proves Writer ran/error stored/physical reap/full protection.close entered/pending child, prior to exact-child cancellation. finally never suppresses original test failure; Timeout/cancellation cannot set control_passed or fake cleanup flags",
    "teardown": "All waits use FUNCTIONAL30s; outer test-only5x bound covers setup plus required real retirement. After recorded failure gate releases before exact-child cancellation, original caller and full close are shield-observed/bounded; only actual terminal close error is retained in case.close_error for fixture's same-object check. Timeout remains unconfirmed debt; no manual pending/loan/retired mutation",
    "existing_controls_held": ["test_cancelled_store_open_keeps_original_pending_worker_until_actual_reap", "test_native_process_interrupt_reaches_original_observer_after_actual_cleanup", "test_retained_job cancellation/reap", "all old test_native_paper_protection controls"],
}
(HERE / "contracts.json").write_text(json.dumps(contracts, indent=2) + "\n", encoding="utf-8")
proof = {
    "status": "CACHE_ONLY_AWAITING_ROOT_TEST_FIRST_SOURCE_ACK_UNRUN",
    "base": contracts["source_pin"],
    "test_candidate_sha256": hashlib.sha256(candidate).hexdigest(),
    "test_patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
    "product_patch_sha256": hashlib.sha256((HERE / "product.patch").read_bytes()).hexdigest(),
    "contracts_sha256": hashlib.sha256((HERE / "contracts.json").read_bytes()).hexdigest(),
    "old_test_definitions_ast_held": held,
    "new_test_node": path + "::test_runtime_error_reaps_publisher_before_joining_protection_child",
    "test_static": json.loads((HERE / "static-test-02/results.json").read_text()),
    "product_static": json.loads((HERE / "static-product-01/results.json").read_text()),
    "step1": "After Root Source ACK create isolated worker from new ACK, commit ONLY new regression+own docs on old product; Root owns one actual old-product bounded RED and cleanup",
    "step2": "Only after actual old RED + further Root ACK apply exact Runtime product patch, preserving RetainedJob sole physical owner and full Protection/Source join; no author runtime",
    "unchanged_source_status": subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip(),
}
if proof["unchanged_source_status"]:
    raise RuntimeError("Tracked files changed during CACHE preparation")
(HERE / "packet-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({name: proof[name] for name in ("test_candidate_sha256", "test_patch_sha256", "product_patch_sha256", "contracts_sha256")}, indent=2))
