"""Freeze current regression/rollback repair with exact inverses; no product imports."""

import ast
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "002cfda5658c7ac4b1623a4158235f1e00ee79d3"
CLAIM = "33cf9d9ae213dad110bcb3e427b0c3c603f7d95b"
SOURCE_CLAIM = "dd25e747bda79b6d0b6f7a310347d611254a093d"
rows = json.loads((HERE / "initial-hashes.json").read_text())["files"]
allow = {
    "test_native_paper_primary_observed": (),
    "test_native_paper_query_lifecycle": (
        "test_hostile_trust_cache_invalidation_requires_actual_budgeted_full_replay",
        "test_genuine_final_census_preserves_unknown_reservation_math_and_actual_debts",
        "test_genuine_query_private_registry_keeps_debt_until_original_physical_reap",
    ),
    "test_native_paper_system_journal": (
        "_actual_setting_chain", "_original_recovery_timing", "_assert_failed_full_retirement",
        "_exercise_genuine_system_source_error",
        "test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history",
    ),
    "test_paper_primary_effect_completion_v2_full": (
        "test_actual_query_v2_same_full_visibility_rollback_and_retirement",
    ),
    "test_paper_primary_effect_index": (),
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def read(path: str) -> bytes:
    return subprocess.run(["git", "show", f"{BASE}:{path}"], cwd=ROOT,
                          check=True, capture_output=True).stdout


def inverse_apply(text: str, patch: str) -> str:
    lines, out, pos = text.splitlines(True), [], 0
    chunks, at = patch.splitlines(True), 2
    while at < len(chunks):
        header = re.fullmatch(r"@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@\n", chunks[at])
        assert header is not None
        start = int(header[1]) - 1
        out.extend(lines[pos:start])
        pos = start
        at += 1
        while at < len(chunks) and not chunks[at].startswith("@@ "):
            action, value = chunks[at][0], chunks[at][1:]
            assert action in " +-"
            if action in " -":
                assert lines[pos] == value
                pos += 1
            if action in " +":
                out.append(value)
            at += 1
    out.extend(lines[pos:])
    return "".join(out)


patches = {part.splitlines()[0][6:]: part
           for part in re.split(r"(?=--- a/)", (HERE / "inverse.patch").read_text()) if part}
assertions = {}
for row in rows:
    path, stem = row["path"], Path(row["path"]).stem
    old, new = (HERE / f"{stem}.original.py").read_bytes(), (HERE / f"{stem}.candidate.py").read_bytes()
    assert sha(old) == row["original_sha256"] and sha(new) == row["candidate_sha256"]
    assert read(path) == old
    if row["changed"]:
        assert inverse_apply(new.decode(), patches[path]).encode() == old
    else:
        assert new == old
    old_tree, tree = ast.parse(old), ast.parse(new)
    if stem == "native_paper":
        last = next(node for node in ast.walk(tree) if isinstance(node, ast.If)
                    and ast.unparse(node.test) == "work._physical_result is not None")
        assert len(last.orelse) == 1 and isinstance(last.orelse[0], ast.If)
        assert ast.unparse(last.orelse[0].test) == "isinstance(work._capture.journal, _NativePaperQueryInput)"
        branch = last.orelse[0]
        last.orelse = []
        assert dump(tree) == dump(old_tree)
        assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                       and node.func.attr == "_retire" for node in ast.walk(branch))
        continue
    for name in allow[stem]:
        old_node = next(node for node in old_tree.body
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
        index = next(i for i, node in enumerate(tree.body)
                     if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
        new_node = tree.body[index]
        assert dump(old_node.args) == dump(new_node.args)
        assert dump(old_node.returns) == dump(new_node.returns)
        before = Counter(ast.unparse(node) for node in ast.walk(old_node) if isinstance(node, ast.Assert))
        after = Counter(ast.unparse(node) for node in ast.walk(new_node) if isinstance(node, ast.Assert))
        assertions[name] = {"removed": list((before-after).elements()),
                            "added": list((after-before).elements())}
        tree.body[index] = old_node
    assert dump(tree) == dump(old_tree)

# Concrete physical producer/lifetime source, sufficient to review the new branch.
spec = {
    "src/trader/sys/service/paper_runtime.py": ("_observe", "_retire", "_retire_primary_failure", "_primary_physical_reaped"),
    "src/trader/sys/service/retained_job.py": ("_reap", "reap"),
    "src/trader/store/repos/paper.py": ("_publish_native_primary_query", "_release_primary_query_delivery", "_retire_native_commit"),
    "src/trader/risk/native_paper.py": ("_retire_accounted_work", "commit_primary_query_async", "release_primary_query_disposition", "_finish_native_paper_journal"),
    "src/trader/sys/service/paper_financial_source.py": ("_finish_primary_key_owned", "_primary_publication_failure", "quiesce_economic"),
    "src/trader/sys/service/paper_entry.py": ("close", "_owner", "_venue_handoff_owner"),
    "tests/unit/service/test_native_paper_order_records.py": ("_registered_timing", "_controlled_manual_chain"),
}
contracts = []
for path, names in spec.items():
    data = read(path)
    tree = ast.parse(data)
    for name in names:
        node = next(node for node in ast.walk(tree)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
        text = ast.get_source_segment(data.decode(), node)
        assert text is not None
        contracts.append({"path": path, "sha256": sha(data), "name": name,
                          "line": node.lineno, "source": text})
(HERE / "source-contracts.json").write_text(json.dumps(contracts, indent=2) + "\n")
for path, name in (
    ("src/trader/risk/native_paper.py", "_retire_accounted_work("),
    ("src/trader/store/repos/paper.py", "_native_returns[work]"),
):
    proc = subprocess.run(["git", "grep", "-n", "-F", name, BASE, "--", "src"],
                          cwd=ROOT, capture_output=True, check=True)
    (HERE / (Path(path).stem + ".producer-references.txt")).write_bytes(proc.stdout)

s2 = json.loads((HERE / "static02/results.json").read_text())
s3 = json.loads((HERE / "static03/results.json").read_text())
for static in (s2, s3):
    assert static["mypy"] == 0 and static["owned_fresh_cache_removed"]
    assert all(row["ruff"] == row["format"] == 0 for row in static["files"].values())
for row in rows:
    static = s3 if row["path"].startswith("src/") else s2
    assert static["files"][row["path"]]["sha256"] == row["candidate_sha256"]

proof = {
    "status": "CACHE_NATIVE_ROLLBACK_SOURCE_AND_FIVE_TEST_CONTRACT_PACKET_NO_RUNTIME",
    "base": BASE, "test_claim": CLAIM, "source_claim": SOURCE_CLAIM,
    "named_source_design": "D-P5-QUERY-ROLLBACK-RETIRE-20261125",
    "original_failures": "Actual9c fullB4247PASS55FAIL/3383.44s archive970619e3cc3421a7957c51ad248e174adb8e0c673fa60180fb810caa23ec81b2; this lane14 cases remain failed until Root changed-source runtime. A3 successes/archivec323 reused separately.",
    "inverse": "Every changed file's inverse restores exact original002 bytes. Native whole-module AST exact after removing only the added last failed-QUERY elif; all prior receipt/result branches/imports/fields/configuration retirement loops unchanged. Test module ASTs exact after restoring only listed helper/test definitions; all argument/return ASTs preserved. Primary-observed and index files byte-identical.",
    "rollback_source": {
        "actual_failure": "Writer catches original body error, transaction rolls back, then records ENTERED+ROLLED_BACK and body_error. No normal result or committed receipt exists. Existing retirement processed receipts/results only, so actual Work remained and PFS conservatively classified UNKNOWN despite a joined physical rollback.",
        "join": "Only production caller is NativePaperRuntime._retire: await original RetainedJob.quiesce, await reap, actual executor.shutdown(wait=True), then actual _job.physical_reaped gates call. The original retained Backend.publish calls Store owner.call synchronously; its real Writer callback/transaction context returns or raises before that retained operation returns. PFS._finish_primary_key_owned also awaits original Store Writer _economic_barrier before _retire_primary_failure. No exception class/future.done/documentation alone supplies physical proof; no new timer/poll/state witness.",
        "marker": "Existing _QueryDisposition is keyed by actual Source query lease; cell.work must be the exact still-retained Work. Original Writer writes markers only after transaction context has exited with inactive transaction and original body_error. New branch locks that actual cell and requires markers exactly ENTERED,ROLLED_BACK plus body_error non-None. No new DTO identity/origin seal or registry is added.",
        "no_store_debt": "_publish_native_primary_query rollback raises before all post-FULL issuance: _native_commits, _native_machine_commits and _native_journal_sources are populated only after the transaction completes; _native_returns/normal physical_result require normal Backend/Store return. Its only in-FULL completion delivery is always removed in the original finally, with original journal._query_full overlay also finally removed. Existing SQL transaction rollback removes all physical audit/outbox/completion writes, and original trust fingerprint/full-replay rules remain. There is no successful Store return/commit/source loan to retire for this path.",
        "minimal_action": "Finish the original captured QUERY via existing _finish_native_paper_journal and remove only this completed actual repository._works entry. Leave its original disposition/error available for PFS original NotSent classification and actual key resource close/release. Never insert a result/receipt, mark successful commit, clear source lifecycle errors or call Store success-retirement without a return.",
        "retained_unknown": "Receipt and physical_result are None by prior branches. COMMITTED/RECEIPT/body-error absent/no markers/different Work/non-QUERY failures do not enter this exact rollback branch and remain debt. All original FULL/CAS/currentness/money/budget/error/receipt checks stay unchanged.",
        "v1": "Frozen-v1 2ba1/static01 preserved: the proposed successful-return backend._retire(work,None) was source-rejected before runtime because it requires a real _native_returns entry. Frozen-v2 preserved with unnecessary DATA identity removed before final. No runtime failure or saving is fabricated from these preparation variants.",
    },
    "test_assertion_delta": assertions,
    "test_contracts": {
        "post_full": "_assert_failed_full_retirement now awaits existing actual Runtime.close and checks same original error FIRST, before observing full-retirement counters/maps. Original physical FULL/machine/source/digest/error/fingerprint assertions unchanged. close_error assigned only after actual original close raises that exact failure.",
        "lifetime": "_actual_setting_chain retains own instance-only forwarding close patch through actor teardown. Original admission.close called once; only exact case.close_error is runtime._failure plus actual closed/retired/physical_reaped allows asserting its existing LIFETIME_CHANGED refusal. Other paths forward unchanged. No fake _closed/retired flags, no body exception swallowing. The old SYSTEM-only class-wide duplicate/count spy is removed; original scenario/exception custody and COMPLETED cycle remain.",
        "recovery_clock": "Nonexistent registry time.max_uncertainty_ms caused actual StopIteration. Use case.clock.service.policy.max_uncertainty_ms exactly as existing _registered_timing; preserve all registered other timing fields. UNKNOWN operating recovery graph/venues={} and refusal behavior untouched.",
        "same_sqlite": "Capture the original physical audit/outbox/order/fill census only after the genuine setting fixture quiesces/closes its Runtime, before original Store/SQLite close. Preserve exact same-file reopen/financial/root/machine/audit/outbox comparison and original intervening-commit negative; no tolerance/new expected values or inference about the extra audit action.",
        "ready": "Real successful ACK QUERY completes eligible original VERIFY/FREEZE debts; READY is asserted with fresh census/no reasons/no remaining, instead of stale HELD. Original actual Query/FULL/completion/audit/pending/duplicate/mixed-version/cold-reopen checks remain.",
        "root": "Final census compares actual head/books/receipts/contexts/records/ledger financial DATA by value; Clock/market-only Root replacement is allowed. Original local UNKNOWN reservation math is never published, actual physical census/debts/final HELD assertions retained.",
        "successful_query_reap": "The actual query disposition/work is consumed while Runtime remains usable. Assert retained job not pending/uncollected and Runtime not closed, plus actual released cell and fresh READY terminal; do not demand whole Runtime._retired on successful live operation. Original during-physical-work release refusal unchanged.",
        "rollback_cases": "Original NotSent/body-error/ROLLED_BACK/unchanged physical census/debt/real resource close assertions remain, so the product branch must fix the real bug; no tests relabel UNKNOWN as success or clear Work/loans.",
    },
    "index_dependency": {
        "manifest_path": "C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-default-contract-repairs-20261125/dependency-v1/manifest.json",
        "owner": "p5_default_contract_repairs/Root", "candidate_sha256": "430d07b5a6e70eb2ca8b0b195e2af0190e687c61c39a21c648d6181431723524",
        "manifest_sha256": "28d7843db52c37d935b457272e20c09b78b179e15e8c88d5d776472792507950",
        "contract": "Unleased receiver helper retained a pre-replay publication while four budget-cut helpers each _current->_sync rebound the current DATA. Default reacquires actual current and proves whole publication DATA equality before original completion. Root adopts once; this packet keeps all original index bytes/oracles and adds no workaround/synthetic duplicate fixture.",
    },
    "static": "Final source static03 GREEN1; unchanged five tests static02 GREEN5 reused (static02 initial total6). AST/Ruff --no-cache via stdin/format/strict mypy, exact read-only current shadows, owned fresh canonical caches removed. Static01 measured4 private-access+1 long-case lint failures/mypy0 preserved; no runtime/tests/gates/imports by author.",
    "pending": "Root coherent contextual adoption incl Default430 and other disjoint source work; same integrated source review for native branch, official full affected scope/x86/owned native acceptance. No saving, phase, UNKNOWN suppression, or5s/6s change claim.",
}
(HERE / "source-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
(HERE / "lesson.txt").write_text(
    "A returned original error proves only the Runtime's documented physical publisher join; await its real full retirement before asserting resource/counter teardown. A Writer-proved rolled-back QUERY has no successful result/receipt, so retire only its actual joined Work/capture from original disposition evidence; never invent success or invoke a success-return retirement API. Keep UNKNOWN when rollback/physical join is unproved. Recovery snapshots belong after real quiescence and before SQLite close; actual Clock policy and value-based financial Root equality replace nonexistent keys/pointer assumptions.\n"
)
files = {str(path.resolve()): {"sha256": sha(path.read_bytes()), "bytes": path.stat().st_size}
         for path in sorted(HERE.rglob("*")) if path.is_file() and path.name != "final-delivery.json"}
manifest = {
    "status": "IMMUTABLE_CACHE_SOURCE_TEST_PACKET_STATIC_GREEN_NO_RUNTIME", "base": BASE,
    "test_claim": CLAIM, "source_claim": SOURCE_CLAIM,
    "changed_paths": [row["path"] for row in rows if row["changed"]],
    "held_test_paths": [row["path"] for row in rows if not row["changed"]],
    "candidate_hashes": rows, "files": files,
    "patch_sha256": sha((HERE / "candidate.patch").read_bytes()),
    "inverse_sha256": sha((HERE / "inverse.patch").read_bytes()),
    "proof_sha256": sha((HERE / "source-proof.json").read_bytes()),
    "dependency": proof["index_dependency"], "pending": proof["pending"],
}
(HERE / "final-delivery.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(json.dumps({"path": str(HERE / "final-delivery.json"),
                  "sha256": sha((HERE / "final-delivery.json").read_bytes()),
                  "proof_sha256": manifest["proof_sha256"]}, indent=2))
